import re
from math import sqrt
from app.services.nlp import concepts, document, similarities, COMPLEMENTS

EXCLUDED_TOPIC_CLAUSE = re.compile(
    r"(?P<included>.+?)\s*,\s*not\s+(?P<excluded>[^,;!?]+?)[.!?]?",
    flags=re.IGNORECASE,
)


def profile(row):
    return {
        'id': row.id, 'name': row.name,
        'initials': ''.join(p[0] for p in row.name.replace('Dr. ', '').split()[:2]),
        'institution': row.institution or '', 'department': row.department, 'areas': row.areas, 'publications': row.publications,
        'complementaryExpertise': row.expertise, 'bio': row.bio,
        'canImportPublications': row.user_id is None and not row.is_demo and any(i.get('provider') == 'orcid' for i in (row.source_identifiers or [])),
        'publicationCount': len(row.publications), 'isDemo': bool(row.is_demo),
        'identities': row.source_identifiers or [],
        'keywords': row.keywords or [], 'expertiseTags': row.expertise_tags or [],
    }


def match(rows, query, mode='similar', own_expertise='', backend='ontology', model_name='', *, with_profiles=True):
    if not rows:
        return []
    search_text = query.strip()
    excluded_topics = set()
    exclusion = EXCLUDED_TOPIC_CLAUSE.fullmatch(search_text)
    if exclusion:
        excluded_topics = set(concepts(exclusion.group("excluded")))
        if excluded_topics:
            search_text = exclusion.group("included").strip()

    docs = [document(r) for r in rows]
    lexical, semantic, engine = similarities(search_text, docs, backend, model_name)
    wanted = set(concepts(search_text)) - excluded_topics
    own = set(concepts(own_expertise))
    missing = wanted - own
    adjacent = (
        {topic for wanted_topic in wanted for topic in COMPLEMENTS.get(wanted_topic, [])}
        - own
        - wanted
        - excluded_topics
    )
    targets = missing if missing and own else adjacent if own else set()
    results = []
    for i, row in enumerate(rows):
        tags = set(concepts(docs[i]))
        if tags & excluded_topics:
            continue
        shared = wanted & tags
        concept_score = len(shared) / sqrt(max(1, len(wanted)) * max(1, len(tags)))
        relevance = (.65 * concept_score + .35 * float(lexical[i])) if wanted else float(lexical[i])
        if semantic is not None:
            relevance = .65 * float(semantic[i]) + .25 * concept_score + .10 * float(lexical[i])
        gaps = targets & tags
        coverage = len(gaps) / max(1, len(targets))
        novelty = 1 - len(tags & own) / max(1, len(tags))
        complementary = coverage * (.6 + .4 * relevance) * novelty if own else 0
        score = complementary if mode == 'complementary' else relevance
        explanation = []
        if shared:
            explanation.append('Related topics: ' + ', '.join(sorted(shared)))
        if gaps:
            explanation.append('Adds expertise beyond your profile: ' + ', '.join(sorted(gaps)))
        if not explanation:
            explanation.append('Text similarity only; no shared topics in the current taxonomy' if score > 0 else 'No evidence of relevance in the available profile')
        results.append({**(profile(row) if with_profiles else {'id': row.id}), 'match': round(100 * score, 1),
            'similarityScore': round(100 * relevance, 1), 'complementaryScore': round(100 * complementary, 1),
            'scoreBreakdown': {'lexical': round(100 * float(lexical[i]), 1), 'concept': round(100 * concept_score, 1), 'embedding': round(100 * float(semantic[i]), 1) if semantic is not None else None, 'gapCoverage': round(100 * coverage, 1)},
            'matchedTopics': sorted(shared), 'complementaryTopics': sorted(gaps), 'scoringMethod': engine,
            'mode': mode, 'whyRecommended': '. '.join(explanation),
            'scoreNote': 'Ranking score (0–100), not a probability. ' + ('Add your expertise in My profile to enable complementary matching.' if not own else 'Based on available publication and profile text.')})
    return sorted(results, key=lambda r: (-r['match'], -r['similarityScore'], r['id']))

