import re
from datetime import timedelta
from fastapi import HTTPException
from sqlalchemy import select
from app.models import AcademicIdentity, ImportRun, Researcher, User
from app.models.entities import utc_now
from app.services.matching import profile
from app.services.nlp import analyze
from app.services.providers import ProviderClient, ProviderError, doi_value, validate_id
from app.core.config import get_settings


def get_profile(db, user, create=False):
    row = db.scalar(select(Researcher).where(Researcher.user_id == user.id))
    if row is None and create:
        row = Researcher(user_id=user.id, name=user.full_name, department='', areas=[], publications=[], expertise='', bio='', is_demo=False, keywords=[], expertise_tags=[])
        db.add(row)
        db.flush()
    return row


def identities(db, user_id):
    return list(db.scalars(select(AcademicIdentity).where(AcademicIdentity.user_id == user_id).order_by(AcademicIdentity.provider)))


def identity_out(item):
    return {'provider': item.provider, 'externalId': item.external_id, 'ownershipVerified': item.ownership_verified,
        'recordFound': item.record_found, 'lastImportAt': item.last_import_at}


def run_out(run):
    return {'id': run.id, 'provider': run.provider, 'status': run.status, 'importedCount': run.imported_count,
            'warnings': run.warnings, 'error': run.error, 'createdAt': run.created_at}


def my_profile(db, user):
    row = get_profile(db, user)
    result = profile(row) if row else {'id': None, 'name': user.full_name, 'initials': '', 'department': '', 'areas': [], 'publications': [], 'complementaryExpertise': '', 'bio': '', 'publicationCount': 0, 'isDemo': False, 'keywords': [], 'expertiseTags': []}
    result['shareContactEmail'] = bool(row and row.share_contact_email)
    result['identities'] = [identity_out(i) for i in identities(db, user.id)]
    result['importHistory'] = [run_out(r) for r in db.scalars(select(ImportRun).where(ImportRun.user_id == user.id).order_by(ImportRun.id.desc()).limit(10))]
    return result


def refresh_nlp(row):
    analysis = analyze(row.publications)
    row.keywords = analysis['keywords']
    row.expertise_tags = analysis['expertiseTags']
    return analysis


def merge_publications(existing, incoming):
    """Merge stable DOI/source identities, then normalized title + year.

    Reimports update metadata and retain cross-provider provenance. Empty
    abstracts never overwrite a previously retrieved abstract.
    """
    merged = []
    for raw in [*existing, *incoming]:
        p = dict(raw)
        p['doi'] = doi_value(p.get('doi')) or None
        title_key = re.sub(r'\W+', '', p.get('title', '').casefold())
        provenance = p.get('provenance', [])
        source_keys = {(s['provider'], s['externalId'], s['sourceId']) for s in provenance}
        found = next((old for old in merged if
            (p['doi'] and old.get('doi') == p['doi']) or
            source_keys.intersection({(s['provider'], s['externalId'], s['sourceId']) for s in old.get('provenance', [])}) or
            (title_key and re.sub(r'\W+', '', old.get('title', '').casefold()) == title_key and old.get('year') == p.get('year') and not (p['doi'] and old.get('doi') and p['doi'] != old['doi']))), None)
        if found is None:
            merged.append(p)
            continue
        sources = [*found.get('provenance', [])]
        for s in provenance:
            if s not in sources:
                sources.append(s)
        for k, v in p.items():
            if v and k not in ('provenance', 'source'):
                found[k] = v
        found['provenance'] = sources
        found['source'] = ' + '.join(sorted({s['provider'].upper() if s['provider'] == 'orcid' else 'Scopus' for s in sources}))
    return sorted(merged, key=lambda p: (str(p.get('year') or ''), p['title']), reverse=True)


def remove_provider_publications(row, provider):
    kept = []
    for p in row.publications:
        sources = p.get('provenance', [])
        remaining = [s for s in sources if s['provider'] != provider]
        if remaining or not sources:
            item = {**p, 'provenance': remaining}
            if remaining:
                item['source'] = ' + '.join(sorted({s['provider'].upper() if s['provider'] == 'orcid' else 'Scopus' for s in remaining}))
            kept.append(item)
    row.publications = kept
    refresh_nlp(row)


def check_import_idle(db, user_id):
    recent = db.scalar(select(ImportRun).where(ImportRun.user_id == user_id, ImportRun.status == 'running', ImportRun.created_at > utc_now() - timedelta(minutes=3)))
    if recent:
        raise HTTPException(409, 'An import is already running. Wait for it to finish.')


def link_identity(db, user, provider, external_id, verified=False, record_found=True):
    # Serialize account mutations on PostgreSQL; the unique verified_key also
    # prevents the same authenticated ORCID from being linked to two users.
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    check_import_idle(db, user.id)
    item = db.scalar(select(AcademicIdentity).where(AcademicIdentity.user_id == user.id, AcademicIdentity.provider == provider))
    row = get_profile(db, user, create=True)
    if item and item.external_id != external_id:
        remove_provider_publications(row, provider)
        item.ownership_verified = False
        item.verified_key = None
        item.last_import_at = None
    if item is None:
        item = AcademicIdentity(user_id=user.id, provider=provider, external_id=external_id)
        db.add(item)
    item.external_id = external_id
    item.ownership_verified = bool(verified or item.ownership_verified)
    item.verified_key = f'{provider}:{external_id}' if item.ownership_verified else None
    item.record_found = record_found
    from sqlalchemy.exc import IntegrityError
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, 'This verified identity is already linked to another account.') from exc
    return item


def import_publications(db, user, provider, token=None):
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    check_import_idle(db, user.id)
    identity = db.scalar(select(AcademicIdentity).where(AcademicIdentity.user_id == user.id, AcademicIdentity.provider == provider))
    if not identity:
        raise HTTPException(409, f'Link your {provider} identifier first.')
    run = ImportRun(user_id=user.id, provider=provider, status='running', imported_count=0, warnings=[])
    db.add(run)
    db.commit()
    try:
        with ProviderClient(get_settings()) as client:
            batch = client.orcid_publications(identity.external_id, token) if provider == 'orcid' else client.scopus_publications(identity.external_id)
        row = get_profile(db, user, create=True)
        row.publications = merge_publications(row.publications, batch.publications)
        refresh_nlp(row)
        identity.last_import_at = utc_now()
        run.status = 'partial' if batch.warnings else 'completed'
        run.warnings = batch.warnings
        run.imported_count = len(batch.publications)
        db.commit()
    except ProviderError as exc:
        db.rollback()
        run = db.get(ImportRun, run.id)
        run.status, run.error = 'failed', str(exc)
        db.commit()
    except Exception:
        db.rollback()
        run = db.get(ImportRun, run.id)
        run.status, run.error = 'failed', 'Import could not be processed. Existing publications were preserved.'
        db.commit()
        import logging
        logging.getLogger(__name__).error('Import processing failed for run %s', run.id)
    return run_out(run)


def refresh_external_orcid(db, row):
    identity = next((item for item in row.source_identifiers or [] if item.get("provider") == "orcid"), None)
    if not identity:
        raise HTTPException(422, "This profile has no ORCID iD")
    try:
        external_id = validate_id("orcid", identity["externalId"])
        settings = get_settings()
        settings = settings.model_copy(update={"import_max_publications": min(10, settings.import_max_publications)})
        with ProviderClient(settings) as client:
            batch = client.orcid_publications(external_id)
    except (ValueError, KeyError) as exc:
        raise HTTPException(422, "This profile has an invalid ORCID iD") from exc
    except ProviderError as exc:
        raise HTTPException(exc.status, str(exc)) from exc

    # Lock only during the merge so provider delays don't hold a database lock.
    row = db.scalar(select(Researcher).where(Researcher.id == row.id)
                    .with_for_update().execution_options(populate_existing=True))
    if row is None or row.user_id is not None or row.is_demo:
        raise HTTPException(404, "Researcher not found")
    identifiers = row.source_identifiers
    if not any(item.get("provider") == "orcid" and item.get("externalId") == external_id for item in identifiers):
        raise HTTPException(409, "The ORCID iD changed. Try refreshing again.")
    row.publications = merge_publications(row.publications, batch.publications)
    refresh_nlp(row)
    refreshed_at = utc_now().isoformat()
    row.source_identifiers = [
        {**item, "lastImportAt": refreshed_at} if item.get("provider") == "orcid" and item.get("externalId") == external_id else item
        for item in identifiers
    ]
    db.commit()
    return {"researcher": profile(row), "warnings": batch.warnings, "importedCount": len(batch.publications)}
