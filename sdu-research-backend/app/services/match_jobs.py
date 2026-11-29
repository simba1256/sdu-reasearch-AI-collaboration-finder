"""Queue initial searches and keep short-lived, user-scoped job results."""
import json
import logging
from uuid import uuid4

import pika
from fastapi import HTTPException
from redis import RedisError

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import User
from app.services.recommendations import MatchInput, get_cache, recommendations

logger = logging.getLogger(__name__)
QUEUE = "research.match.v1"
JOB_TTL = 600


def job_key(user_id: int, job_id: str) -> str:
    return f"research:match-job:v2:{user_id}:{job_id}"


def broker_connection():
    params = pika.URLParameters(get_settings().rabbitmq_url)
    params.socket_timeout = 2
    params.stack_timeout = 4
    params.blocked_connection_timeout = 3
    return pika.BlockingConnection(params)


def submit_job(user_id: int, request: MatchInput) -> str | None:
    cache = get_cache()
    if cache is None or not get_settings().rabbitmq_url:
        return None
    job_id = uuid4().hex
    key = job_key(user_id, job_id)
    try:
        cache.set(key, '{"status":"pending"}', ex=JOB_TTL)
        with broker_connection() as connection:
            channel = connection.channel()
            channel.queue_declare(queue=QUEUE, durable=True)
            channel.confirm_delivery()
            body = json.dumps({"job_id": job_id, "user_id": user_id,
                               "request": request.model_dump()})
            channel.basic_publish(
                exchange="", routing_key=QUEUE, body=body, mandatory=True,
                properties=pika.BasicProperties(delivery_mode=2, expiration=str(JOB_TTL * 1000)),
            )
    except (RedisError, pika.exceptions.AMQPError, OSError):
        logger.warning("Match job queue unavailable; running the search in the API")
        return None
    return job_id


def job_status(user_id: int, job_id: str):
    cache = get_cache()
    if cache is None:
        raise HTTPException(503, "Background search is unavailable.")
    try:
        value = cache.get(job_key(user_id, job_id))
    except RedisError as exc:
        raise HTTPException(503, "Could not check background search. Please retry.") from exc
    if value is None:
        raise HTTPException(404, "This search has expired. Start the search again.")
    return json.loads(value)


def process_job(body: bytes):
    payload = json.loads(body)
    cache = get_cache()
    if cache is None:
        raise RuntimeError("Redis is required by the match worker")
    key = job_key(payload["user_id"], payload["job_id"])
    value = cache.get(key)
    if value is None or json.loads(value)["status"] != "pending":
        return
    try:
        with SessionLocal() as db:
            user = db.get(User, payload["user_id"])
            if user is None:
                raise HTTPException(404, "Account no longer exists.")
            items = recommendations(db, user, MatchInput.model_validate(payload["request"]))
        result = {"status": "ready", "items": items}
    except HTTPException as exc:
        result = {"status": "failed", "error": exc.detail}
    except Exception:
        logger.exception("Background match calculation failed")
        result = {"status": "failed", "error": "Search failed. Please retry."}
    cache.set(key, json.dumps(result), ex=JOB_TTL, xx=True)
