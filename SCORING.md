# NLP and collaborator ranking

## 1. Publication analysis

Input: imported title + available abstract. HTML tags and URLs are removed; whitespace is normalized. No abstract is generated when a provider does not supply one.

`app/services/nlp.py` contains:

- `TOPICS`: 22 canonical research areas and English/Russian aliases.
- `COMPLEMENTS`: explicitly authored adjacent areas/methods that can support a project.
- `keywords`: TF-IDF over unigrams/bigrams; mean importance across publications; top 20 phrases.
- `concepts`: whole-term matching of aliases, including common English plural endings.
- `analyze`: profile keyword list, expertise tags, evidence aliases, number of supporting publications, abstract coverage.

Tags are recalculated after every successful/partial import and can also be recalculated from My profile. Manual profile areas are preserved separately from inferred tags.

Example: `NLP`, `text classification`, `language model`, `анализ текста` map to `Natural Language Processing`. `clinical`, `patient`, `медицине` map to `Healthcare`.

The default taxonomy does not handle arbitrary morphology, negation, sarcasm or all scientific terminology. A sentence saying “we do not study cancer” may still contribute a medical signal if it contains a medical alias. Extend the dictionary or use a trained model and evaluate it for your domain.

## 2. Candidate representation

Candidate text combines manual areas, expertise, biography and publication titles/abstracts. This supports new researchers with no imported publications and richer profiles after importing. Cached TF-IDF matrices are keyed by actual document content, so profile edits and imports invalidate the representation.

The current account's researcher row is excluded from its recommendations. Public directory records created by the CLI are separate entries and are not automatically claimed/merged with a user's account.

Let:

- Q = set of topics recognized in the research idea.
- P = set of topics recognized in a candidate profile.
- U = set of topics in the current user's profile and onboarding interests.
- L = TF-IDF cosine similarity between query and candidate (0–1).
- T = |Q ∩ P| / sqrt(|Q| × |P|), or 0 when either set is empty.

TF-IDF uses unigram/bigram features, English/Russian stopwords, sublinear term frequency and at most 20,000 vocabulary entries. It is fitted on candidate profiles; unseen query tokens do not create artificial similarity.

## 3. Similar expertise score

Default mode:

```text
R = 0.65 × T + 0.35 × L       if query has recognized topics
R = L                       otherwise
similarityScore = 100 × R
```

Meaning is represented through topic synonyms, while L adds exact-text discrimination. This is deliberately labelled `bilingual-ontology-tfidf-v1` in API responses and described in the UI. It is not presented as neural semantic matching.

Optional `NLP_BACKEND=sentence-transformers`:

```text
E = max(0, cosine(query_embedding, candidate_embedding))
R = 0.65 × E + 0.25 × T + 0.10 × L
similarityScore = 100 × R
```

Embeddings are normalized. Model: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, configurable through `EMBEDDING_MODEL`. API identifies this mode as `multilingual-embeddings-hybrid-v1`. The first request may need to download the model; failures return a clear 503 instead of falling back without disclosure.

## 4. Complementary expertise score

A complementary collaborator must add a relevant area beyond your existing expertise; being unrelated is not enough.

1. If U is empty, complementary score is zero.
2. If Q contains areas you do not have, target skills G = Q − U.
3. Otherwise G is the union of curated adjacent areas for Q, excluding Q and U.
4. Candidate coverage C = |G ∩ P| / max(1, |G|).
5. Novelty N = 1 − |P ∩ U| / max(1, |P|).

```text
complementaryScore = 100 × C × (0.60 + 0.40 × R) × N
```

The result is zero when no target skills are covered. The novelty factor reduces candidates whose recognized expertise is already mostly present in your profile. This is a heuristic which should be calibrated on user judgements, not a trained prediction of team effectiveness.

Example:

- Your expertise: Machine Learning.
- Idea: Machine learning for medical diagnosis.
- Missing area: Healthcare.
- A healthcare specialist ranks above an unrelated astrophysicist in complementary mode.

The model does not currently infer every implicit project requirement. For best results, describe the topic, intended method and application domain explicitly.

## 5. API output

`GET /api/v1/matches?query=...&mode=similar|complementary`

- `match`: the selected mode's score, rounded to one decimal.
- `similarityScore`, `complementaryScore`: both scores for comparison.
- `scoreBreakdown`: lexical, concept, embedding (null in offline mode), gapCoverage.
- `matchedTopics`, `complementaryTopics`: concrete reasons.
- `whyRecommended`, `scoreNote`, `scoringMethod`: human-readable explanation and algorithm metadata.

Sorting: chosen score descending, topic relevance descending, then stable researcher ID. All values are ranking scores, not probabilities or percentages of “compatibility”. No minimum score is artificially assigned to unrelated researchers. The UI filters scores below 0.1 to avoid presenting zero-evidence matches.

## 6. Evaluation

Tests cover Russian/English aliases, irrelevant queries, score bounds, missing expertise and a complementary clinical example. A stub encoder verifies the optional embedding branch arithmetic; it does not measure the quality of the real embedding model. Synthetic seed records are for demonstrations, not evidence of accuracy.

Before a real deployment, collect judged query–researcher pairs and measure Recall@k, nDCG@k and agreement with expert judgments separately for similar and complementary search. Evaluate missing abstracts, interdisciplinary profiles, popular terms and language variation. Weights and taxonomy should then be tuned on validation data, not chosen to inflate demo scores.
