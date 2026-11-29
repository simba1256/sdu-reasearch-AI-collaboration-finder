# Sprint 5 — Recommendation refinement and researcher discovery

## Audit of the submitted archive

| User story | Before | Delivered in Sprint 5 |
| --- | --- | --- |
| Feedback-Based Recommendation Re-Ranking | Connect/Pass persisted, but the frontend advanced through a fixed ranking | Session-scoped topic feedback, reranking after each decision, reviewed-card exclusion and reset |
| Researcher Search & Filters | Basic text search; no independent institution field | Server-side department, research area, institution and expertise filters, combined with text search and pagination |
| External Researcher Discovery | CLI import through ORCID/Scopus; no website discovery | Explicit ORCID public search, persistent discovery records, publication evidence import and SDU/all/external scope |

The archive already had Tinder-style cards, Connect/Pass persistence and Match Explanation. They were not missing.

## Run / update

Keep your existing .env values and database. Replace the application source with this version. Do not delete database volumes.

From the folder containing the top-level compose.yaml:

```sh
docker compose up --build -d
```

The API startup runs `alembic upgrade head`. Migration `0004_sprint5` adds institution and a nullable feedback session identifier. Existing selections are preserved; earlier decisions without a session ID do not affect new sessions.

For local execution:

```sh
python start-local.py
```

Or in an already configured backend environment, run `python -m alembic upgrade head` before starting the server.

Legacy account/demo profiles receive SDU University as the project default. Legacy external CLI imports receive unknown institution. Correct actual affiliations in My profile; old data did not separately record institution. SDU detection recognizes SDU, SDU University and Suleyman Demirel University, case-insensitively. Unknown affiliation is included in the non-SDU/unknown pool, not asserted to be international.

## Feedback behavior

Matches creates a browser-tab session ID in sessionStorage and submits it with Connect/Pass. Only the authenticated user's selections in that session are used. Connect also saves the collaborator; no invitation is sent. Pass is persisted. Both hide the reviewed candidate and trigger a fresh request.

For a remaining candidate, the adjustment is:

`10 × (mean topic Jaccard overlap with Connect profiles − mean overlap with Pass profiles)`

The adjustment is between −10 and +10 points. It is added to the selected mode's base score and clipped to 0–100. Candidates with zero base relevance receive no feedback boost. The original SimilarityScore and ComplementaryScore remain visible; the selected score includes feedback. Ranking ties use similarity score and then ID. This is a transparent heuristic, not a trained online-learning model.

Reset session feedback starts a new ID without deleting saved collaborators. Reloading the tab retains the current session; a different user cannot access another user's feedback. Each user/candidate retains its latest selection, rather than a full event history.

## Directory and external discovery

Open Researchers. Combine Department, Research area, Institution and Expertise with the text search. The website uses case-insensitive exact selections, combined with AND. Research area includes supplied areas and extracted expertise tags. Expertise includes expertise text and extracted tags. The API retains substring search for clients that omit exact_filters=true. Filters run before server pagination (100 records per page; Load more fetches the next page).

Candidate pool options are available in Matches and Researchers: all stored profiles, SDU only, or beyond SDU / unknown affiliation. Matches defaults to all stored researchers, retaining the original behavior.

To find new researchers, select an available topic under Discover beyond SDU and click Search ORCID. The endpoint requests up to 10 public records (API maximum 20). Public ORCID names and institutions are stored; IDs are deduplicated and never establish ownership. No synthetic profiles or publications are created by discovery. Missing department, expertise and publications remain empty.

Click Import public publication evidence on a discovered candidate to import up to 10 works per request (or the lower IMPORT_MAX_PUBLICATIONS setting), merge duplicates and extract NLP tags. Then return to Matches with external researchers included. A bare name/affiliation-only discovery record may have no topic relevance until publication evidence is imported. Scopus import via the original CLI and profile workflows remains available; website discovery uses ORCID.

ORCID availability, public visibility, rate limits and configured access apply. On a denied request, configure ORCID_PUBLIC_TOKEN or ORCID client credentials as supported by your account. Provider errors are displayed and no fabricated fallback results are returned. Live provider access with the user's credentials was not verified here.

## Acceptance checks

1. Search an idea with several candidates. Connect one; confirm it is saved and the next ranking is fetched. Pass another; confirm it disappears and topic-overlapping remaining candidates receive a negative adjustment. Inspect Base score / Session feedback in score details.
2. Reset the feedback session; the original ranking returns. Existing saved collaborators remain available.
3. Use a second account; confirm the first account's feedback does not affect its ranking.
4. Combine all four directory filters, clear them, switch scope and load another page if available.
5. Search ORCID, inspect source IDs/affiliation, repeat the search and confirm no duplicate ID. Import publication evidence and search its topics in Matches.
6. Test provider denial or missing credentials; the UI should show the returned error.

## Verification in this update

- 31 backend tests passed, including five new Sprint 5 cases (one parameterized).
- Frontend production build and ESLint passed.
- SQLite migration: fresh upgrade, upgrade from 0003, downgrade to 0003 and re-upgrade passed.
- Discovery and enrichment tests use controlled provider responses; no live ORCID/Scopus success is claimed.
- Browser interaction smoke test could not run because this environment lacks Chromium and the browser download failed. Use the acceptance checks above for final UI review.
- PostgreSQL migration execution was not available in this environment.

## Dropdown filter update

Researcher name, Department, Research Area, Institution and Expertise now use native dropdowns. All / All researchers clears each selection. Search scope remains a dropdown. ORCID discovery also uses a topic dropdown, so no text entry is required on the Researchers page.

`GET /api/v1/researcher-filter-options` supplies nonblank, case-insensitively deduplicated values from the entire directory, excluding the user's own profile. Options include records beyond the first page. Imported publication expertise tags are included in Research Area and Expertise, even when manually entered areas are empty. Options refresh after discovery/publication import on the page, or when the page is reopened.

No database migration is required for this update. Preserve the .env next to the top-level compose.yaml and existing database volumes; rebuild both frontend and API using `docker compose up --build -d`, then refresh the browser.

Verified: 31 backend tests, frontend production build and ESLint. The new regression case covers 206 researchers, choices beyond page one, exact name/department matching, combined filters, tag-only imported research areas and authentication. Browser interaction verification remains pending as described above.
