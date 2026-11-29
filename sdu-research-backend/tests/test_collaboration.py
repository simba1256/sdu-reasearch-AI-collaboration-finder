from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text

from app.db.session import get_db
from app.main import app
from app.models import AcademicIdentity, Researcher, User
from app.services.providers import ProviderClient, ProviderError, PublicationBatch
from test_api import client, signup

API = "/api/v1"


def make_profile(client, headers, name, **kwargs):
    result = client.put(f"{API}/users/me/profile", headers=headers, json={
        "name": name, "areas": ["Healthcare"], **kwargs,
    })
    assert result.status_code == 200, result.text
    return result.json()["id"]


def test_saved_history_and_private_contact(client):
    alice, bob = signup(client), signup(client, "bob@sdu.edu.kz")
    bob_id = make_profile(client, bob, "Bob")
    detail = f"{API}/researchers/{bob_id}"
    assert "contactEmail" not in client.get(detail, headers=alice).json()
    make_profile(client, bob, "Bob", share_contact_email=True)
    assert client.get(detail, headers=alice).json()["contactEmail"] == "bob@sdu.edu.kz"
    client.put(f"{API}/users/me/profile", headers=bob, json={"name": "Bob renamed"})
    assert client.get(detail, headers=alice).json()["contactEmail"] == "bob@sdu.edu.kz"
    make_profile(client, bob, "Bob", share_contact_email=False)
    assert "contactEmail" not in client.get(detail, headers=alice).json()

    for session, decision in (("search-a", "connect"), ("search-b", "pass")):
        response = client.put(f"{API}/matches/{bob_id}/decision", headers=alice, json={
            "text": "Healthcare projects", "session_id": session, "decision": decision,
        })
        assert response.status_code == 200, response.text

    assert client.get(detail, headers=alice).json()["saved"]
    assert [r["id"] for r in client.get(f"{API}/connections", headers=alice).json()] == [bob_id]
    assert client.delete(f"{detail}/decision", headers=alice).status_code == 200
    assert not client.get(detail, headers=alice).json()["saved"]
    path = f"{API}/recommendation-history"
    recent = client.get(f"{path}?limit=1", headers=alice).json()
    assert recent["hasMore"] and recent["items"][0]["decision"] == "pass"
    assert client.get(f"{path}?offset=1", headers=alice).json()["items"][0]["decision"] == "connect"
    assert client.get(path, headers=bob).json()["items"] == []


def test_requests_are_private_and_only_recipient_can_respond(client):
    alice = signup(client)
    bob = signup(client, "bob@sdu.edu.kz")
    other = signup(client, "other@sdu.edu.kz")
    bob_id = make_profile(client, bob, "Bob")
    path = f"{API}/collaboration-requests"
    body = {"researcher_id": bob_id, "message": "  Let’s study health records.  "}
    assert client.post(path, headers=bob, json=body).status_code == 422
    assert client.post(path, headers=alice, json={**body, "message": " "}).status_code == 422
    response = client.post(path, headers=alice, json=body)
    assert response.status_code == 201, response.text
    item = f"{path}/{response.json()['id']}"
    assert client.post(path, headers=alice, json=body).status_code == 409
    assert client.get(path, headers=other).json() == []
    request = client.get(path, headers=bob).json()[0]
    assert request["direction"] == "received" and request["message"] == body["message"].strip()
    assert client.put(item, headers=alice, json={"status": "accepted"}).status_code == 404
    assert client.put(item, headers=other, json={"status": "accepted"}).status_code == 404
    assert client.put(item, headers=bob, json={"status": "accepted"}).status_code == 200
    assert client.put(item, headers=bob, json={"status": "declined"}).status_code == 409
    assert client.get(path, headers=alice).json()[0]["status"] == "accepted"
    assert client.get(f"{API}/researchers/{bob_id}", headers=alice).json()["collaborationStatus"] == "accepted"


def test_network_admin_refresh_and_demo_visibility(client, monkeypatch):
    alice, bob = signup(client), signup(client, "bob@sdu.edu.kz")
    root = make_profile(client, alice, "Alice")
    other = make_profile(client, bob, "Bob")
    with next(app.dependency_overrides[get_db]()) as db:
        alice_user = db.scalar(select(User).where(User.email == "alice@sdu.edu.kz"))
        alice_user.is_admin = True
        db.add(AcademicIdentity(user_id=alice_user.id, provider="orcid", external_id="0000-0002-1825-0097"))
        external = Researcher(name="External researcher", department="", areas=[], publications=[], expertise="", bio="",
                              source_identifiers=[{"provider": "orcid", "externalId": "0000-0002-1825-0097"}])
        demo = Researcher(name="Demo", department="", areas=["Healthcare"], publications=[], expertise="", bio="", is_demo=True)
        db.add_all([external, demo])
        db.commit()
        external_id, demo_id = external.id, demo.id
    groups = client.get(f"{API}/researchers/{root}/network", headers=alice).json()
    assert groups == [{"topic": "Healthcare", "researchers": [{"id": other, "name": "Bob"}]}]
    assert client.get(f"{API}/researchers/{demo_id}", headers=alice).status_code == 404
    assert demo_id not in [r["id"] for r in client.get(f"{API}/researchers", headers=alice).json()]
    assert client.post(f"{API}/collaboration-requests", headers=alice,
                       json={"researcher_id": external_id, "message": "Hello"}).status_code == 422
    path = f"{API}/admin/academic-refresh"
    assert client.get(path, headers=bob).status_code == 403
    assert client.post(f"{path}/{root}", headers=bob).status_code == 403
    assert {r["id"] for r in client.get(path, headers=alice).json()} == {root, external_id}
    monkeypatch.setattr(ProviderClient, "orcid_publications", lambda *_: PublicationBatch(
        publications=[{"title": "Clinical NLP", "abstract": "Research on medical records."}]))
    for rid in (root, external_id):
        target = f"{path}/{rid}"
        assert client.post(target, headers=alice).json() == {"importedCount": 1, "partial": False}
        assert client.post(target, headers=alice).status_code == 200
        assert client.get(f"{API}/researchers/{rid}", headers=bob).json()["publicationCount"] == 1
    assert all(row["lastRefreshedAt"] for row in client.get(path, headers=alice).json())

    def fail(*_):
        raise ProviderError("Unavailable")

    monkeypatch.setattr(ProviderClient, "orcid_publications", fail)
    assert client.post(f"{path}/{root}", headers=alice).status_code == 502
    assert client.post(f"{path}/{external_id}", headers=alice).status_code >= 400
    assert client.get(f"{API}/researchers/{root}", headers=bob).json()["publicationCount"] == 1


def test_migration_only_removes_demo_profiles_and_preserves_previous_reviews(tmp_path, monkeypatch):
    from app.core.config import get_settings

    url = f"sqlite:///{tmp_path / 'upgrade.db'}"
    monkeypatch.setattr(get_settings(), "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, "0004_sprint5")
    engine = create_engine(url)
    with engine.begin() as db:
        db.execute(text("INSERT INTO users (id, full_name, email, password_hash, onboarding_completed, created_at) "
                        "VALUES (1, 'Member', 'member@sdu.edu.kz', 'test', true, CURRENT_TIMESTAMP)"))
        db.execute(text("INSERT INTO researchers (id, user_id, name, is_demo, department, areas, publications, expertise, bio) VALUES "
                        "(3, NULL, 'Demo', true, '', '[]', '[]', '', ''), "
                        "(4, NULL, 'ORCID', false, '', '[]', '[]', '', ''), "
                        "(5, 1, 'Member', false, '', '[]', '[]', '', '')"))
        db.execute(text("INSERT INTO selections (user_id, researcher_id, decision, session_id) VALUES "
                        "(1, 3, 'connect', 'old'), (1, 4, 'connect', 'old')"))
    command.upgrade(config, "head")
    with engine.begin() as db:
        assert db.execute(text("SELECT id FROM researchers ORDER BY id")).scalars().all() == [4, 5]
        assert db.execute(text("SELECT researcher_id FROM selections")).scalars().all() == [4]
        assert db.execute(text("SELECT researcher_id FROM match_reviews")).scalars().all() == [4]
        assert db.execute(text("SELECT is_admin FROM users WHERE id = 1")).scalar() == 0
    engine.dispose()
