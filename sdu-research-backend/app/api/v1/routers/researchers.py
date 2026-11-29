from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models import CollaborationRequest, User, Researcher, Selection
from app.repositories.researchers import list_researchers, save_decision
from app.services import academic
from app.services.matching import profile
from app.services.related_researchers import related_researchers
from app.services.recommendations import MatchInput, is_local, recommendations
from app.services.nlp import document
from app.services.match_jobs import job_status, submit_job
from app.core.config import get_settings

router = APIRouter(tags=["researchers"])


def filtered_rows(db, user, q='', department='', research_area='', institution='', expertise='', scope='all', exact_filters=False):
    def contains(needle, text):
        return needle.strip().casefold() in text.casefold()
    def selected(needle, values):
        if not needle.strip():
            return True
        return any(needle.strip().casefold() == v.strip().casefold() for v in values) if exact_filters else contains(needle, ' '.join(values))
    rows = []
    for r in list_researchers(db):
        local = is_local(r)
        if r.user_id == user.id or (scope == 'local' and not local) or (scope == 'external' and local):
            continue
        if all([(selected(q, [r.name]) if exact_filters else contains(q, r.name + ' ' + r.department + ' ' + (r.institution or '') + ' ' + document(r))),
                selected(department, [r.department]), selected(institution, [r.institution or '']),
                selected(research_area, [*r.areas, *[t['tag'] for t in (r.expertise_tags or [])]]),
                selected(expertise, [r.expertise, *[t['tag'] for t in (r.expertise_tags or [])]])]):
            rows.append(r)
    return rows


@router.get('/researcher-filter-options')
def filter_options(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Read the complete directory, not the first page of cards.
    values = {key: {} for key in ['name', 'department', 'research_area', 'institution', 'expertise']}
    def add(key, value):
        text = (value or '').strip()
        if text:
            values[key].setdefault(text.casefold(), text)
    for row in list_researchers(db):
        if row.user_id == user.id:
            continue
        for key in ['name', 'department', 'institution']:
            add(key, getattr(row, key))
        for area in row.areas:
            add('research_area', area)
        add('expertise', row.expertise)
        for tag in row.expertise_tags or []:
            add('research_area', tag['tag'])
            add('expertise', tag['tag'])
    return {key: sorted(items.values(), key=str.casefold) for key, items in values.items()}


def directory_profiles(db, user_id, rows):
    if not rows:
        return []
    saved = set(db.scalars(select(Selection.researcher_id).where(
        Selection.user_id == user_id, Selection.decision == "connect",
        Selection.researcher_id.in_([row.id for row in rows]),
    )))
    return [{**profile(row), "saved": row.id in saved} for row in rows]


@router.get("/researchers")
def directory(q: str = Query(default='', max_length=200), department: str = Query(default='', max_length=200),
    research_area: str = Query(default='', max_length=200), institution: str = Query(default='', max_length=200),
    expertise: str = Query(default='', max_length=500), exact_filters: bool = False, scope: Literal['local', 'external', 'all'] = 'all',
    offset: int = Query(default=0, ge=0), limit: int = Query(default=100, ge=1, le=200),
    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = filtered_rows(db, user, q, department, research_area, institution, expertise, scope, exact_filters)
    return directory_profiles(db, user.id, rows[offset:offset + limit])


class DiscoveryIn(BaseModel):
    query: str = Field(min_length=3, max_length=200)
    limit: int = Field(default=10, ge=1, le=20)


@router.post('/researchers/discover')
def discover_external(data: DiscoveryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.services.discovery import discover
    from app.services.providers import ProviderClient, ProviderError
    if len(data.query.strip()) < 3:
        raise HTTPException(422, 'Enter at least 3 characters')
    try:
        with ProviderClient(get_settings()) as client:
            rows = discover(db, client, data.query.strip(), data.limit)
        return {'researchers': directory_profiles(db, user.id, [r for r in rows if r.user_id != user.id]),
                'note': 'Public ORCID metadata. Missing expertise and publication evidence are not inferred. Import publication evidence from the researcher card to enable topic matching.'}
    except ProviderError as exc:
        db.rollback()
        raise HTTPException(exc.status, str(exc)) from exc


@router.get("/matches")
def matches(
    query: str = Query(min_length=3, max_length=2000),
    mode: Literal["similar", "complementary"] = "similar",
    limit: int = Query(default=100, ge=1, le=200),
    scope: Literal['local', 'external', 'all'] = 'all',
    session_id: str | None = Query(default=None, min_length=1, max_length=64),
    min_score: float = Query(default=0, ge=0, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if len(query.strip()) < 3:
        raise HTTPException(422, "Research idea must contain at least 3 characters")
    return recommendations(db, user, MatchInput(
        text=query, mode=mode, limit=limit, scope=scope,
        session_id=session_id, min_score=min_score,
    ))


@router.post("/matches/jobs")
def start_match(
    data: MatchInput, user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    job_id = submit_job(user.id, data)
    if job_id:
        return {"status": "pending", "jobId": job_id}
    return {"status": "ready", "items": recommendations(db, user, data)}


@router.get("/matches/jobs/{job_id}")
def match_status(job_id: str, user: User = Depends(get_current_user)):
    return job_status(user.id, job_id)


@router.post('/researchers/{researcher_id}/import')
def enrich_external(researcher_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(Researcher, researcher_id)
    if row is None or row.is_demo:
        raise HTTPException(404, "Researcher not found")
    if row.user_id is not None:
        raise HTTPException(403, "Use My profile to import your own publications")
    return academic.refresh_external_orcid(db, row)


@router.get("/researchers/{researcher_id}/network")
def network(researcher_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(Researcher, researcher_id)
    if row is None or row.is_demo:
        raise HTTPException(404, "Researcher not found")
    return related_researchers(row, list_researchers(db))


@router.get("/researchers/{researcher_id}")
def researcher(
    researcher_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(Researcher, researcher_id)
    if row is None or row.is_demo:
        raise HTTPException(404, "Researcher not found")
    result = profile(row)
    result["isOwnProfile"] = row.user_id == user.id
    result["canRequestCollaboration"] = row.user_id is not None and not result["isOwnProfile"]
    if result["canRequestCollaboration"]:
        result["collaborationStatus"] = db.scalar(select(CollaborationRequest.status).where(
            CollaborationRequest.sender_id == user.id, CollaborationRequest.recipient_id == row.user_id,
        ))
    result["saved"] = db.scalar(select(Selection.id).where(
        Selection.user_id == user.id, Selection.researcher_id == row.id, Selection.decision == "connect",
    )) is not None
    if row.user_id:
        result["identities"] = [academic.identity_out(item) for item in academic.identities(db, row.user_id)]
        if row.share_contact_email:
            owner = db.get(User, row.user_id)
            if owner:
                result["contactEmail"] = owner.email
    return result

class DecisionIn(BaseModel):
    decision: Literal["pass", "connect"]
    session_id: str | None = Field(default=None, min_length=1, max_length=64)


class MatchDecisionIn(MatchInput):
    decision: Literal["pass", "connect"]
    session_id: str = Field(min_length=1, max_length=64)


@router.put("/matches/{researcher_id}/decision")
def decide_and_rerank(
    researcher_id: int, data: MatchDecisionIn,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    candidate = db.get(Researcher, researcher_id)
    if candidate is None or candidate.is_demo or candidate.user_id == user.id:
        raise HTTPException(404, "Researcher not found")
    save_decision(db, user.id, researcher_id, data.decision, data.session_id, data.text)
    return recommendations(db, user, data)


@router.put("/researchers/{researcher_id}/decision")
def decide(
    researcher_id: int,
    data: DecisionIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    candidate = db.get(Researcher, researcher_id)
    if candidate is None or candidate.is_demo or candidate.user_id == user.id:
        raise HTTPException(404, "Researcher not found")
    save_decision(db, user.id, researcher_id, data.decision, data.session_id)
    return {"decision": data.decision}


@router.get("/connections")
def connections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Researcher)
        .join(Selection)
        .where(Selection.user_id == user.id, Selection.decision == "connect", Researcher.is_demo.is_(False))
        .order_by(Selection.id.desc())
    )
    return [profile(row) for row in rows]


@router.delete("/researchers/{researcher_id}/decision")
def remove_decision(researcher_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from sqlalchemy import delete
    db.execute(delete(Selection).where(Selection.user_id == user.id, Selection.researcher_id == researcher_id))
    db.commit()
    return {"status": "removed"}
