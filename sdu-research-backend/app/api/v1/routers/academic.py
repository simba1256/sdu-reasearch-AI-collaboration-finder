import hashlib
import secrets
from datetime import timedelta
from typing import Literal
from urllib.parse import urlencode
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from app.api.dependencies import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models import User, AcademicIdentity, OAuthState
from app.models.entities import utc_now
from app.services import academic
from app.services.nlp import analyze
from app.services.providers import ProviderClient, ProviderError, validate_id

router = APIRouter(tags=['academic'])
Provider = Literal['orcid', 'scopus']


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    institution: str = Field(default='SDU University', max_length=200)
    department: str = Field(default='', max_length=200)
    bio: str = Field(default='', max_length=2000)
    expertise: str = Field(default='', max_length=500)
    share_contact_email: bool | None = None
    areas: list[str] = Field(default_factory=list, max_length=20)

    @field_validator('name')
    @classmethod
    def name_not_blank(cls, text):
        if len(text.strip()) < 2:
            raise ValueError('Name must contain at least 2 characters')
        return text.strip()

    @field_validator('areas')
    @classmethod
    def areas_clean(cls, values):
        result = list(dict.fromkeys(v.strip() for v in values if v.strip()))
        if any(len(v) > 100 for v in result):
            raise ValueError('Area must be at most 100 characters')
        return result


class LinkIn(BaseModel):
    external_id: str = Field(min_length=6, max_length=100)
    import_publications: bool = True


class AnalyzeIn(BaseModel):
    text: str = Field(min_length=3, max_length=20000)


@router.get('/users/me/profile')
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return academic.my_profile(db, user)


@router.put('/users/me/profile')
def update_profile(data: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = academic.get_profile(db, user, create=True)
    for name in ['name', 'institution', 'department', 'bio', 'expertise', 'areas']:
        setattr(row, name, getattr(data, name))
    if data.share_contact_email is not None:
        row.share_contact_email = data.share_contact_email
    db.commit()
    return academic.my_profile(db, user)


@router.get('/academic/status')
def status(user: User = Depends(get_current_user)):
    s = get_settings()
    return {'orcidOAuthConfigured': bool(s.orcid_client_id and s.orcid_client_secret),
            'orcidPublicTokenConfigured': bool(s.orcid_public_token), 'orcidSandbox': s.orcid_sandbox,
            'scopusConfigured': bool(s.scopus_api_key), 'nlpBackend': s.nlp_backend,
            'maxPublications': s.import_max_publications}


@router.put('/academic/identities/{provider}')
def link(provider: Provider, data: LinkIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        external_id = validate_id(provider, data.external_id)
        with ProviderClient(get_settings()) as client:
            if provider == 'orcid':
                client.orcid_person(external_id)
            else:
                client.scopus_person(external_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    identity = academic.link_identity(db, user, provider, external_id)
    result = {'identity': academic.identity_out(identity), 'import': None}
    if data.import_publications:
        result['import'] = academic.import_publications(db, user, provider)
    return result


@router.delete('/academic/identities/{provider}')
def unlink(provider: Provider, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    academic.check_import_idle(db, user.id)
    item = db.scalar(select(AcademicIdentity).where(AcademicIdentity.user_id == user.id, AcademicIdentity.provider == provider))
    if not item:
        raise HTTPException(404, 'Identity is not linked')
    row = academic.get_profile(db, user)
    if row:
        academic.remove_provider_publications(row, provider)
    db.delete(item)
    db.commit()
    return {'status': 'unlinked'}


@router.post('/academic/import/{provider}')
def import_works(provider: Provider, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return academic.import_publications(db, user, provider)


@router.post('/academic/analyze')
def analyze_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = academic.get_profile(db, user, create=True)
    result = academic.refresh_nlp(row)
    db.commit()
    return result


@router.post('/nlp/analyze')
def analyze_text(data: AnalyzeIn, user: User = Depends(get_current_user)):
    if not data.text.strip():
        raise HTTPException(422, 'Enter research text')
    return analyze([{'title': '', 'abstract': data.text}])


@router.post('/academic/orcid/authorize')
def authorize(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_settings()
    if not s.orcid_client_id or not s.orcid_client_secret:
        raise HTTPException(503, 'Configure ORCID_CLIENT_ID and ORCID_CLIENT_SECRET on the server.')
    state = secrets.token_urlsafe(32)
    db.execute(delete(OAuthState).where(OAuthState.expires_at < utc_now()))
    db.add(OAuthState(state_hash=hashlib.sha256(state.encode()).hexdigest(), user_id=user.id, expires_at=utc_now()+timedelta(minutes=10)))
    db.commit()
    host = 'https://sandbox.orcid.org' if s.orcid_sandbox else 'https://orcid.org'
    return {'url': host + '/oauth/authorize?' + urlencode({'client_id': s.orcid_client_id, 'response_type': 'code', 'scope': '/authenticate', 'redirect_uri': s.orcid_redirect_uri, 'state': state})}


@router.get('/academic/orcid/callback')
def callback(state: str = Query(min_length=20, max_length=200), code: str | None = Query(default=None, max_length=1000), error: str | None = Query(default=None, max_length=100), db: Session = Depends(get_db)):
    s = get_settings()
    # Single-use atomic consume also rejects expired states and concurrent replay.
    user_id = db.execute(delete(OAuthState).where(OAuthState.state_hash == hashlib.sha256(state.encode()).hexdigest(), OAuthState.expires_at > utc_now()).returning(OAuthState.user_id)).scalar_one_or_none()
    db.commit()
    if user_id is None:
        raise HTTPException(400, 'Invalid or expired ORCID authorization state. Start again from My profile.')
    destination = s.frontend_url.rstrip('/') + '/profile?'
    if error or not code:
        return RedirectResponse(destination + urlencode({'orcid': 'cancelled'}), status_code=303)
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(400, 'Account no longer exists')
    try:
        with ProviderClient(s) as client:
            token = client.exchange_code(code)
        external_id = validate_id('orcid', token.get('orcid', ''))
        academic.link_identity(db, user, 'orcid', external_id, verified=True)
        run = academic.import_publications(db, user, 'orcid', token.get('access_token'))
        outcome = 'linked' if run['status'] == 'completed' else 'linked-import-warning'
    except (ProviderError, ValueError):
        outcome = 'failed'
    return RedirectResponse(destination + urlencode({'orcid': outcome}), status_code=303)
