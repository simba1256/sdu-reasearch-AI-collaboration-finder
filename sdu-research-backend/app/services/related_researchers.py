from collections import defaultdict

from app.services.nlp import concepts, document


def topic_labels(row):
    labels = {}
    for label in [*row.areas, *[tag["tag"] for tag in row.expertise_tags or []], *sorted(concepts(document(row)))]:
        label = label.strip()
        if label:
            labels.setdefault(label.casefold(), label)
    return labels


def related_researchers(root, rows):
    """Build a bounded network with edges supported by shared research topics."""
    topics = topic_labels(root)
    if not topics:
        return []
    groups = defaultdict(list)
    for row in rows:
        if row.id == root.id or row.is_demo:
            continue
        shared = topics.keys() & topic_labels(row).keys()
        for topic in shared:
            groups[topic].append((len(shared), row))

    result = []
    for topic in sorted(groups, key=lambda key: (-len(groups[key]), key))[:5]:
        ranked = sorted(groups[topic], key=lambda pair: (-pair[0], pair[1].name.casefold(), pair[1].id))
        result.append({
            "topic": topics[topic],
            "researchers": [{"id": row.id, "name": row.name} for _, row in ranked[:4]],
        })
    return result
