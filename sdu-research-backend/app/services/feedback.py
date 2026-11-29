from app.services.nlp import concepts, document

def rerank(ranked, topic_sets, selections):
    reviewed = {s.researcher_id for s in selections}
    positive = [topic_sets[s.researcher_id] for s in selections if s.decision == 'connect' and s.researcher_id in topic_sets]
    negative = [topic_sets[s.researcher_id] for s in selections if s.decision == 'pass' and s.researcher_id in topic_sets]
    def affinity(tags, samples):
        return sum(len(tags & t) / max(1, len(tags | t)) for t in samples) / max(1, len(samples))
    results = []
    for result in ranked:
        if result['id'] in reviewed:
            continue
        result = result.copy()
        tags = topic_sets[result['id']]
        adjustment = round(10 * (affinity(tags, positive) - affinity(tags, negative)), 1) if result['match'] > 0 else 0
        result['baseScore'] = result['match']
        result['feedbackAdjustment'] = adjustment
        result['match'] = round(max(0, min(100, result['match'] + adjustment)), 1)
        if adjustment:
            result['whyRecommended'] += f'. Session feedback adjustment: {adjustment:+.1f} points based on Connect/Pass topic overlap'
        results.append(result)
    return sorted(results, key=lambda r: (-r['match'], -r['similarityScore'], r['id']))


