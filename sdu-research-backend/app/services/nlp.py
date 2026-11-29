"""Deterministic bilingual concept NLP; optional multilingual sentence embeddings.

The default is an explainable ontology + TF-IDF model, not a trained language
model. Scores are retrieval heuristics, not probabilities of collaboration.
"""
import re
from functools import lru_cache
from html import unescape

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.metrics.pairwise import cosine_similarity

# Editable vocabulary: canonical expertise -> phrases used in publications/ideas.
TOPICS = {
    'Machine Learning': ['machine learning', 'ml', 'artificial intelligence', 'ai', 'deep learning', 'neural network', 'predictive model', 'машинное обучение', 'машинного обучения', 'нейронные сети', 'искусственный интеллект'],
    'Natural Language Processing': ['natural language processing', 'nlp', 'text mining', 'language model', 'sentiment analysis', 'text classification', 'text analysis', 'clinical note', 'document classification', 'textual analysis', 'chatbot', 'large language model', 'llm', 'обработка естественного языка', 'анализ текста', 'языковая модель', 'языковые модели', 'чат бот'],
    'Computer Vision': ['computer vision', 'image processing', 'image recognition', 'object detection', 'medical imaging', 'компьютерное зрение', 'распознавание изображений'],
    'Healthcare': ['healthcare', 'health care', 'medical', 'clinical', 'patient', 'diagnosis', 'disease', 'hospital', 'medicine', 'медицина', 'медицине', 'медицинских', 'пациент', 'диагностика', 'здравоохранение'],
    'Education': ['education', 'learning analytics', 'student', 'teaching', 'classroom', 'pedagogy', 'образование', 'образовании', 'студент', 'обучение студентов'],
    'Psychology': ['psychology', 'mental health', 'wellbeing', 'well-being', 'behavioral', 'cognitive', 'anxiety', 'психология', 'психическое здоровье', 'тревожность'],
    'Statistics': ['statistics', 'statistical', 'causal inference', 'survey design', 'randomized trial', 'experimental design', 'статистика', 'статистический', 'опрос', 'эксперимент'],
    'Bioinformatics': ['bioinformatics', 'genomics', 'genome', 'dna', 'rna', 'proteomics', 'sequencing', 'биоинформатика', 'геном', 'геномика'],
    'Biotechnology': ['biotechnology', 'molecular biology', 'cell culture', 'laboratory', 'biochemistry', 'биотехнология', 'молекулярная биология', 'лаборатория'],
    'Cybersecurity': ['cybersecurity', 'cyber security', 'intrusion detection', 'malware', 'network security', 'кибербезопасность', 'вредоносный'],
    'Privacy': ['privacy', 'differential privacy', 'federated learning', 'data protection', 'confidentiality', 'конфиденциальность', 'защита данных'],
    'Climate Science': ['climate', 'climate change', 'global warming', 'carbon emission', 'климат', 'изменение климата'],
    'Remote Sensing': ['remote sensing', 'satellite', 'earth observation', 'geospatial', 'gis', 'satellite imaging', 'спутниковые снимки', 'дистанционное зондирование'],
    'Astrophysics': ['astrophysics', 'astronomy', 'galaxy', 'stellar', 'cosmology', 'астрофизика', 'астрономия'],
    'Renewable Energy': ['renewable energy', 'solar energy', 'wind energy', 'power grid', 'energy storage', 'возобновляемая энергия', 'солнечная энергия'],
    'Economics': ['economics', 'economic', 'econometrics', 'labor market', 'policy evaluation', 'экономика', 'эконометрика'],
    'Finance': ['finance', 'financial', 'credit risk', 'portfolio', 'banking', 'финансы', 'кредитный риск'],
    'Robotics': ['robotics', 'robot', 'autonomous', 'control system', 'робототехника', 'автономный'],
    'Materials Science': ['materials science', 'nanomaterial', 'polymer', 'semiconductor', 'battery', 'материаловедение', 'наноматериал'],
    'Agriculture': ['agriculture', 'crop', 'soil', 'irrigation', 'farming', 'сельское хозяйство', 'урожай', 'почва'],
    'Water Resources': ['water resources', 'water quality', 'hydrology', 'flood', 'drought', 'водные ресурсы', 'качество воды'],
    'Sociology': ['sociology', 'social inequality', 'community', 'migration', 'социология', 'миграция'],
}
COMPLEMENTS = {
    'Machine Learning': ['Statistics', 'Privacy'],
    'Natural Language Processing': ['Psychology', 'Statistics', 'Privacy'],
    'Computer Vision': ['Robotics', 'Statistics'],
    'Healthcare': ['Statistics', 'Bioinformatics', 'Privacy'],
    'Education': ['Psychology', 'Statistics'],
    'Psychology': ['Statistics', 'Education'],
    'Bioinformatics': ['Biotechnology', 'Statistics', 'Machine Learning'],
    'Biotechnology': ['Bioinformatics', 'Statistics'],
    'Cybersecurity': ['Privacy', 'Machine Learning'],
    'Climate Science': ['Remote Sensing', 'Water Resources', 'Statistics'],
    'Remote Sensing': ['Climate Science', 'Computer Vision', 'Agriculture'],
    'Renewable Energy': ['Materials Science', 'Economics'],
    'Economics': ['Statistics', 'Sociology'],
    'Finance': ['Statistics', 'Cybersecurity'],
    'Robotics': ['Computer Vision', 'Materials Science'],
    'Agriculture': ['Remote Sensing', 'Water Resources'],
    'Water Resources': ['Climate Science', 'Remote Sensing'],
}
RU_STOP = set('и в на с для по это как из о об а к от при мы они их что который исследования исследование анализ метод методы результаты работа использование using study studies research results method methods based approach paper data'.split())
STOPWORDS = sorted(set(ENGLISH_STOP_WORDS) | RU_STOP)


def clean(text):
    text = re.sub(r'<[^>]+>', ' ', unescape(str(text or '')))
    text = re.sub(r'https?://\S+', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def normalize(text):
    return re.sub(r'[^\w\s]', ' ', clean(text).lower().replace('ё', 'е'))


def concepts(text):
    value = normalize(text)
    found = {}
    for topic, aliases in TOPICS.items():
        hits = [a for a in [topic.lower(), *aliases] if re.search(r'(?<!\w)' + re.escape(normalize(a)) + r'(?:s|es)?(?!\w)', value)]
        if hits:
            found[topic] = sorted(set(hits))
    return found


def keywords(documents, limit=20):
    docs = [normalize(d) for d in documents if clean(d)]
    if not docs:
        return []
    try:
        vectorizer = TfidfVectorizer(stop_words=STOPWORDS, ngram_range=(1, 2), max_features=8000, token_pattern=r'(?u)\b[^\W\d_][^\W\d_]+\b')
        matrix = vectorizer.fit_transform(docs)
    except ValueError:
        return []
    scores = np.asarray(matrix.mean(axis=0)).ravel()
    features = vectorizer.get_feature_names_out()
    ranked = sorted(zip(features, scores), key=lambda item: (-item[1], item[0]))
    return [{'keyword': str(word), 'weight': round(float(weight), 4)} for word, weight in ranked[:limit]]


def analyze(publications):
    documents = [clean(p.get('title', '')) + '. ' + clean(p.get('abstract', '')) for p in publications]
    evidence = {}
    for p, text in zip(publications, documents):
        for tag, hits in concepts(text).items():
            item = evidence.setdefault(tag, {'tag': tag, 'keywords': set(), 'publicationCount': 0})
            item['keywords'].update(hits)
            item['publicationCount'] += 1
    tags = [{**v, 'keywords': sorted(v['keywords'])} for v in evidence.values()]
    tags.sort(key=lambda x: (-x['publicationCount'], x['tag']))
    return {'keywords': keywords(documents), 'expertiseTags': tags, 'publicationCount': len(publications), 'abstractCount': sum(bool(p.get('abstract')) for p in publications), 'method': 'bilingual-ontology-tfidf-v1'}


def document(row):
    return clean(' '.join([*row.areas, row.expertise, row.bio, *[p.get('title', '') + ' ' + p.get('abstract', '') for p in row.publications]]))


@lru_cache(maxsize=1)
def embedding_model(model_name):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(model_name)


def similarities(query, documents, backend='ontology', model_name=''):
    # An LRU keyed by full document text invalidates after imports/edits.
    lexical = lexical_scores(query, tuple(documents))
    if backend == 'sentence-transformers':
        model = embedding_model(model_name)
        vectors = model.encode([query, *documents], normalize_embeddings=True)
        semantic = np.clip(vectors[1:] @ vectors[0], 0, 1)
        return lexical, semantic, 'multilingual-embeddings-hybrid-v1'
    return lexical, None, 'bilingual-ontology-tfidf-v1'


@lru_cache(maxsize=8)
def lexical_index(documents):
    vectorizer = TfidfVectorizer(stop_words=STOPWORDS, ngram_range=(1, 2), sublinear_tf=True, max_features=20000)
    matrix = vectorizer.fit_transform(documents)
    return vectorizer, matrix


def lexical_scores(query, documents):
    if not documents:
        return np.array([])
    try:
        vectorizer, matrix = lexical_index(documents)
        return cosine_similarity(vectorizer.transform([query]), matrix)[0]
    except ValueError:
        return np.zeros(len(documents))
