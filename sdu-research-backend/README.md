# SDU Research backend

FastAPI, SQLAlchemy, Alembic; PostgreSQL or SQLite for local development.

See [../README.md](../README.md) for full setup, API credentials, bulk import and known limitations; [../SCORING.md](../SCORING.md) describes NLP and scoring.

## Manual local setup

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
# For SQLite set DATABASE_URL=sqlite:///./research.db and choose a random JWT_SECRET.
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m uvicorn app.main:app --reload
```

On Linux/macOS use `.venv/bin/python`.

## Main endpoints

All paths below have prefix `/api/v1`. Except registration/login and the OAuth callback, they require the bearer access token returned by auth endpoints. Swagger: `/docs`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register`, `/auth/login` | Authentication |
| GET | `/users/me` | Account |
| PUT | `/users/me/interests` | Onboarding interests |
| GET / PUT | `/users/me/profile` | Own academic profile |
| GET | `/academic/status` | Configuration flags without secrets |
| PUT | `/academic/identities/{orcid,scopus}` | Validate and link ID; import by default |
| DELETE | `/academic/identities/{orcid,scopus}` | Unlink and remove source-specific imported works |
| POST | `/academic/orcid/authorize` | Begin authenticated ORCID OAuth linking |
| GET | `/academic/orcid/callback` | Consume state, exchange code, verify ownership, import |
| POST | `/academic/import/{orcid,scopus}` | Refresh linked provider works |
| POST | `/academic/analyze` | Recompute own publication keywords/tags |
| POST | `/nlp/analyze` | Preview analysis of `{ "text": "..." }` |
| GET | `/researchers?q=...&offset=0&limit=100` | Directory |
| GET | `/researchers/{id}` | Full public profile |
| GET | `/matches?query=...&mode=similar&min_score=0&limit=100` | Ranked search |
| PUT / DELETE | `/researchers/{id}/decision` | Save/pass/remove; does not contact anyone |
| GET | `/connections` | Own saved collaborators |
| GET | `/recommendation-history` | Private history of saved and skipped matches |
| GET / POST | `/collaboration-requests` | List or send in-app requests |
| PUT | `/collaboration-requests/{id}` | Accept or decline a received request |
| GET | `/researchers/{id}/network` | Researchers grouped by shared topic |
| GET / POST | `/admin/academic-refresh`, `/admin/academic-refresh/{id}` | List ORCID profiles or refresh one as an administrator |
| GET / POST | `/research-queries` | Own research idea history |

Link body: `{ "external_id": "0000-0002-1825-0097", "import_publications": true }`.
The sample ID is for format illustration; users should link their own identifier.

Import responses have `status=completed|partial|failed`, `importedCount`, `warnings`, and `error`. `importedCount` is source records processed, not newly inserted rows; an idempotent refresh may process many records without increasing the profile count. A failed import is a recorded job result, so the endpoint returns HTTP 200 with `status=failed`. Validation/configuration failures during linking use 4xx/503.

## Files

- `app/services/providers.py`: network connectors, identifier validation, payload normalization.
- `app/services/academic.py`: linking, deduplication, import audit and NLP refresh.
- `app/services/nlp.py`: concepts, phrases, optional embedding model.
- `app/services/matching.py`: ranking and profile serialization.
- `app/api/v1/routers/academic.py`: owner-only academic routes and OAuth callback.
- `app/scripts/import_directory.py`: public profile import without creating accounts.
- `migrations/versions/0003_academic.py`: additive migration from the original schema.

## Tests

```text
python -m pytest -q
```

Provider responses are mocked with httpx transports. Real credentials are not used in automated tests.
