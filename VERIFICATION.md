# Verification report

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
