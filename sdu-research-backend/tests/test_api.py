import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-with-at-least-thirty-two-characters"
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
import pytest
from app.main import app
from app.db.session import Base, get_db
from app.models import Researcher
from app.services.matching import match


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)

    def override():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def signup(c, email="alice@sdu.edu.kz"):
    r = c.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alice Researcher",
            "email": email,
            "password": "Research123!",
        },
    )
    assert r.status_code == 201, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def test_account_onboarding_and_query_isolation(client):
    assert client.get("/api/v1/users/me").status_code == 401
    headers = signup(client)
    assert (
        client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Alice",
                "email": "alice@sdu.edu.kz",
                "password": "Research123!",
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": "alice@sdu.edu.kz", "password": "bad"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "ALICE@sdu.edu.kz", "password": "Research123!"},
        ).status_code
        == 200
    )
    for interests in [["NLP", "NLP", " AI "], ["NLP", "AI"], ["AI"], []]:
        r = client.put(
            "/api/v1/users/me/interests", headers=headers, json={"interests": interests}
        )
        assert r.status_code == 200, r.text
        assert r.json()["onboarding_completed"] is True
    assert client.get("/api/v1/users/me", headers=headers).json()["interests"] == []
    assert (
        client.post(
            "/api/v1/research-queries", headers=headers, json={"text": "  "}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/research-queries", headers=headers, json={"text": "NLP healthcare"}
        ).status_code
        == 201
    )
    assert len(client.get("/api/v1/research-queries", headers=headers).json()) == 1
    second = signup(client, "bob@sdu.edu.kz")
    assert client.get("/api/v1/research-queries", headers=second).json() == []
    assert client.get("/api/v1/researchers/999", headers=headers).status_code == 404
    assert client.get("/api/v1/matches?query=AI", headers=headers).status_code == 422
    assert client.get("/api/v1/matches?query=NLP", headers=headers).status_code == 200


def test_matching_changes_with_query():
    rows = [
        Researcher(
            id=1,
            name="A",
            department="CS",
            areas=["Natural Language Processing"],
            publications=[],
            expertise="Text",
            bio="Demo",
        ),
        Researcher(
            id=2,
            name="B",
            department="Physics",
            areas=["Astrophysics"],
            publications=[],
            expertise="Space",
            bio="Demo",
        ),
    ]
    assert match(rows, "NLP")[0]["id"] == 1
    assert match(rows, "Astrophysics")[0]["id"] == 2
    assert match(rows, "unrelated")[0]["match"] == 0


def test_seed_is_repeatable(monkeypatch):
    import demo_fixture as seed

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(seed, "SessionLocal", lambda: Session(engine))
    seed.main()
    seed.main()
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Researcher)) == 100
