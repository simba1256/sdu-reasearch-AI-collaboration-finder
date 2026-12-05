"""Run the application against synthetic data and controlled ORCID responses for QA."""

import uvicorn
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app
from app.models import AcademicIdentity, Researcher, User
from app.services.providers import ProviderClient, ProviderError, PublicationBatch


ORCID = "0000-0002-1825-0097"
UNAVAILABLE_ORCID = "0000-0001-5109-3700"


def seed_profiles():
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == "qa-admin@sdu.edu.kz")):
            return
        admin = User(email="qa-admin@sdu.edu.kz", full_name="QA Admin", is_admin=True,
                     password_hash=hash_password("TestPassword123!"), onboarding_completed=True)
        member = User(email="qa-member@sdu.edu.kz", full_name="QA SDU Researcher",
                      password_hash=hash_password("TestPassword123!"), onboarding_completed=True)
        db.add_all([admin, member])
        db.flush()
        db.add_all([
            Researcher(name="QA SDU Researcher", user_id=member.id, institution="SDU University",
                       department="Computer Science", areas=["Machine Learning"], publications=[],
                       expertise="Machine Learning", bio="", share_contact_email=True),
            Researcher(name="QA External Researcher", institution="Oxford", department="Computing",
                       areas=["Machine Learning"], publications=[], expertise="Machine Learning", bio=""),
            Researcher(name="QA Unrelated Researcher", institution="Oxford", department="History",
                       areas=["Numismatics"], publications=[{"title": "QA Earlier Publication"}],
                       expertise="Numismatics", bio="",
                       source_identifiers=[{"provider": "orcid", "externalId": UNAVAILABLE_ORCID}]),
            AcademicIdentity(user_id=member.id, provider="orcid", external_id=ORCID, record_found=True),
            AcademicIdentity(user_id=member.id, provider="scopus", external_id="123456789", record_found=True),
        ])
        db.commit()


def request(_client, method, url, **kwargs):
    if method == "GET" and url.endswith("/expanded-search/") and kwargs["params"]["q"] == '"machine learning"':
        return {"expanded-result": [{"orcid-id": "0000-0002-1694-233X", "given-names": "QA Discovered",
                                     "family-names": "Researcher", "institution-name": ["Oxford"]}]}
    raise ProviderError("ORCID unavailable in the QA fixture", 503)


def orcid_publications(_client, external_id, _token=None):
    if external_id != ORCID:
        raise ProviderError("ORCID unavailable in the QA fixture", 503)
    return PublicationBatch(publications=[{"title": "Machine Learning for Clinical Records",
                                           "abstract": "A synthetic publication for the acceptance run."}])


if __name__ == "__main__":
    if get_settings().database_url != "sqlite:///./ci-research.db":
        raise SystemExit("The QA server requires the isolated ci-research.db database.")
    seed_profiles()
    ProviderClient.request = request
    ProviderClient.orcid_publications = orcid_publications
    uvicorn.run(app, host="127.0.0.1", port=8000)
