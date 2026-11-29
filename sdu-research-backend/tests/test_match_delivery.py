
    
  
import json
from types import SimpleNamespace

from sqlalchemy import select

from test_api import client, signup  # noqa: F401 - pytest fixture
from test_sprint5 import add_rows
from app.db.session import get_db
from app.main import app
from app.models import Researcher
from app.services import match_jobs, recommendations

INPUT = {"text": "Machine Learning Healthcare", "session_id": "demo-session"}


class Cache:
    """Keep the Redis boundary in memory during the test suite."""

    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, *, ex, xx=False):
        assert ex > 0
        if not xx or key in self.values:
            self.values[key] = value


def test_new_registration_requires_exact_sdu_domain(client):
    for address in ["alice@example.com", "alice@sub.sdu.edu.kz", "alice@sdu.edu.kz.example.com"]:
        reply = client.post("/api/v1/auth/register", json={
            "full_name": "Alice Example", "email": address, "password": "Passw0rd!",
        })
        assert reply.status_code == 422
    signup(client, "alice@SDU.EDU.KZ")


def test_feedback_reuses_base_ranking_and_profile_edit_invalidates_cache(client, monkeypatch):
    headers = signup(client)
    add_rows()
    cache = Cache()
    monkeypatch.setattr(recommendations, "get_cache", lambda: cache)
    original = recommendations.match
    calls = []

    def measure(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(recommendations, "match", measure)
    first = client.post("/api/v1/matches/jobs", headers=headers, json=INPUT).json()["items"]
    candidate = first[0]["id"]
    reply = client.put(f"/api/v1/matches/{candidate}/decision", headers=headers,
                       json={**INPUT, "decision": "connect"})
    assert reply.status_code == 200
    updated = reply.json()
    assert candidate not in [item["id"] for item in updated]
    assert any(item["feedbackAdjustment"] > 0 for item in updated)
    assert len(calls) == 1

    database = app.dependency_overrides[get_db]
    with next(database()) as db:
        row = db.scalar(select(Researcher).where(Researcher.id == candidate))
        row.areas = ["Astrophysics"]
        db.commit()
    refreshed = client.post("/api/v1/matches/jobs", headers=headers, json=INPUT)
    assert refreshed.status_code == 200
    assert len(calls) == 2


def test_background_job_is_user_scoped_and_pollable(client, monkeypatch):
    headers = signup(client)
    other = signup(client, "other@sdu.edu.kz")
    add_rows()
    cache = Cache()
    messages = []

    class Channel:
        def queue_declare(self, **kwargs):
            assert kwargs["durable"]

        def confirm_delivery(self):
            pass

        def basic_publish(self, **kwargs):
            messages.append(kwargs["body"])

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def channel(self):
            return Channel()

    monkeypatch.setattr(match_jobs, "get_settings", lambda: SimpleNamespace(rabbitmq_url="amqp://test"))
    monkeypatch.setattr(match_jobs, "get_cache", lambda: cache)
    monkeypatch.setattr(match_jobs, "broker_connection", Connection)
    monkeypatch.setattr(match_jobs, "SessionLocal", lambda: next(app.dependency_overrides[get_db]()))

    pending = client.post("/api/v1/matches/jobs", headers=headers, json=INPUT).json()
    assert pending["status"] == "pending"
    path = f"/api/v1/matches/jobs/{pending['jobId']}"
    assert client.get(path, headers=headers).json() == {"status": "pending"}
    assert client.get(path, headers=other).status_code == 404
    assert len(messages) == 1
    assert json.loads(messages[0])["job_id"] == pending["jobId"]
    match_jobs.process_job(messages[0])
    result = client.get(path, headers=headers).json()
    assert result["status"] == "ready"
    assert result["items"]
    match_jobs.process_job(messages[0])
    assert client.get(path, headers=headers).json() == result

