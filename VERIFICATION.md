# Verification report

## 5 December 2026 local run

Windows, Python 3.12, Node.js 26, SQLite, Chrome and Playwright. Backend: **38 passed**. Frontend: **production build and ESLint passed**. Browser: **14 passed**, including QA-18–QA-24 and the seven existing checks. The Swagger check used local copies of the Swagger UI assets.

| Case | Observed result |
| --- | --- |
| QA-18 | All Researchers returned two eligible candidates. SDU Only returned one SDU candidate. The directory stayed usable after a simulated ORCID search failure. |
| QA-19 | Saving twice produced one entry. Remove from saved cleared it, and it stayed removed on reload. |
| QA-20 | The recipient accepted and declined separate requests. The empty form was disabled, the API rejected the duplicate, and the sender could not respond as the recipient. |
| QA-21 | ORCID and Scopus link targets were correct. The email appeared with sharing enabled and disappeared when sharing was disabled. |
| QA-22 | Save and Skip appeared in the reviewer's history. A separate account showed its empty state. |
| QA-23 | A shared topic linked to a related profile. An unrelated profile displayed the empty state. |
| QA-24 | Repeating a publication refresh left one stored record. A regular user was denied access, and a simulated provider failure preserved the existing publication. |

The browser job in [the Software testing workflow](.github/workflows/software-testing.yml) runs the application with an isolated SQLite database and synthetic profiles. It stores the Playwright report and screenshots as the `browser-evidence` artifact. ORCID discovery and publication refresh use controlled responses. Live provider access, public deployment and moderated sessions with real participants are outside the scope of this run.

## Earlier verification

Verified against the delivered source, using Python 3.12, Node 24 and SQLite:

- **25 backend tests passed** (`python -m pytest -q`).
- **Frontend production build passed** (`npm run build`).
- **Frontend lint passed** (`npm run lint`).
- Alembic upgrade from an empty database passed.
- Alembic model/schema comparison reported no new upgrade operations.
- Upgrade from the original `0002_researchers` schema preserved an existing researcher row.
- Seed created 100 demo researchers and 300 synthetic publications; rerunning did not duplicate profiles.
- Chromium browser flow passed: registration, onboarding, Russian NLP preview, similar and complementary search, saving/removing a collaborator, profile edit and persistence after reload, publications page, directory filter, researcher details/abstracts, logout.
- No JavaScript page errors during that browser flow.
- At 390px viewport width, the academic profile page had no horizontal overflow.

Provider tests use controlled httpx transports. They cover ORCID person/works responses, Scopus pagination, abstracts denied by provider access, DOI deduplication across sources, refreshes, unlinking, rate limits, time budget, malformed responses, account isolation, single-use/expired OAuth states and prevention of duplicate verified identity claims.

Not verified with live credentials: ORCID authorization and Scopus subscription entitlements. The optional sentence-transformers branch was tested with a stub encoder; the real model was not downloaded or benchmarked. Docker/PostgreSQL deployment and the Windows launcher have not been executed on a Windows machine in this environment. Browser/API testing used the default offline NLP engine.

The test run emitted a dependency deprecation warning about Starlette TestClient/httpx; it did not affect the results.
