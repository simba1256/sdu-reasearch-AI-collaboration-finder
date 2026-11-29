"""Cache the base scores independently of a user's Connect/Pass decisions."""
import hashlib
import json
import logging
from functools import lru_cache
from typing import Literal

from fastapi import HTTPException
from pydantic import Field
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry
from sqlalchemy import select

from app.core.config import get_settings
from app.models import MatchReview
from app.repositories.researchers import list_researchers
from app.schemas import QueryIn
from app.services.academic import get_profile
from app.services.feedback import rerank
from app.services.matching import match, profile
from app.services.nlp import concepts, document

logger = logging.getLogger(__name__)


class MatchInput(QueryIn):
    mode: Literal["similar", "complementary"] = "similar"
    scope: Literal["local", "external", "all"] = "all"
    limit: int = Field(default=100, ge=1, le=200)
    min_score: float = Field(default=0, ge=0, le=100)
    session_id: str | None = Field(default=None, min_length=1, max_length=64)


@lru_cache(maxsize=4)
def redis_client(url: str) -> Redis:
    return Redis.from_url(url, decode_responses=True, socket_connect_timeout=1,
                          socket_timeout=1, retry=Retry(NoBackoff(), 0))


def get_cache() -> Redis | None:
    url = get_settings().redis_url
    return redis_client(url) if url else None


def is_local(researcher) -> bool:
    return (researcher.institution or "").strip().casefold() in {
        "sdu", "sdu university", "suleyman demirel university",
    }


def recommendations(db, user, request: MatchInput):
    settings = get_settings()
    own = get_profile(db, user)
    interests = " ".join(sorted(interest.name for interest in user.interests))
    own_text = (document(own) if own else "") + " " + interests
    rows = [row for row in list_researchers(db) if row.user_id != user.id]
    cache = get_cache()
    base = None
    if cache is not None:
        # A changed profile, publication, interest or model selects a new key.
        # Scope stays outside the key because the base scores cover all scopes.
        evidence = [
            [row.id, row.areas, row.expertise, row.bio,
             [[item.get("title"), item.get("abstract")] for item in row.publications]]
            for row in rows
        ]
        snapshot = [user.id, request.text, request.mode, own_text, settings.nlp_backend,
                    settings.embedding_model, evidence]
        revision = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        key = f"research:ranking:v1:{revision}"
        try:
            stored = cache.get(key)
            if stored:
                base = json.loads(stored)
        except (RedisError, ValueError):
            logger.warning("Ranking cache read failed; computing the ranking")

    if base is None:
        try:
            ranked = match(rows, request.text, request.mode, own_text,
                           settings.nlp_backend, settings.embedding_model, with_profiles=False)
        except (ImportError, OSError, RuntimeError) as exc:
            raise HTTPException(503, "Embedding model unavailable. Install the NLP dependencies or set NLP_BACKEND=ontology.") from exc
        base = {"ranked": ranked, "topics": {str(row.id): sorted(concepts(document(row))) for row in rows}}
        if cache is not None:
            try:
                cache.set(key, json.dumps(base), ex=settings.match_cache_ttl_seconds)
            except RedisError:
                logger.warning("Ranking cache write failed")

    selections = []
    if request.session_id:
        selections = list(db.scalars(select(MatchReview).where(
            MatchReview.user_id == user.id, MatchReview.session_id == request.session_id,
        )))
    topics = {int(row_id): set(values) for row_id, values in base["topics"].items()}
    ranked = rerank(base["ranked"], topics, selections)
    allowed = {row.id: row for row in rows if request.scope == "all"
               or is_local(row) == (request.scope == "local")}
    finalists = [item for item in ranked if item["id"] in allowed
                 and item["match"] >= request.min_score][:request.limit]
    return [{**profile(allowed[item["id"]]), **item} for item in finalists]
