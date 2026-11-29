"""Explicit, bounded discovery through public ORCID expanded search."""
from sqlalchemy import select
from app.models import Researcher
from app.services.providers import ProviderClient, validate_id
from app.services.nlp import clean

def discover(db, client: ProviderClient, query, limit):
    # Treat the idea as a phrase, not user-supplied provider query syntax.
    phrase = query.replace('\\', ' ').replace('"', ' ')
    data = client.request('GET', client.orcid_api + '/expanded-search/',
        headers=client.orcid_headers(), params={'q': '"' + phrase + '"', 'rows': limit, 'start': 0})
    if 'expanded-result' not in data:
        from app.services.providers import ProviderError
        raise ProviderError('Unexpected ORCID discovery response.')
    existing = list(db.scalars(select(Researcher).where(Researcher.is_demo.is_(False))))
    found = []
    for item in (data.get('expanded-result') or [])[:limit]:
        try:
            external_id = validate_id('orcid', item.get('orcid-id', ''))
        except ValueError:
            continue
        row = next((r for r in existing if any(i.get('provider') == 'orcid' and i.get('externalId') == external_id for i in (r.source_identifiers or []))), None)
        if row is None:
            name = clean(' '.join([item.get('given-names') or '', item.get('family-names') or '']))
            if not name:
                continue
            institutions = item.get('institution-name') or []
            if isinstance(institutions, str):
                institutions = [institutions]
            institution = clean('; '.join(institutions))[:200]
            row = Researcher(name=name[:120], department='', institution=institution,
                areas=[], publications=[], expertise='', bio='Public ORCID discovery metadata. Publication evidence has not been imported.',
                is_demo=False, source_identifiers=[{'provider': 'orcid', 'externalId': external_id,
                'ownershipVerified': False, 'recordFound': True}], keywords=[], expertise_tags=[])
            db.add(row)
            existing.append(row)
        found.append(row)
    db.commit()
    return found
