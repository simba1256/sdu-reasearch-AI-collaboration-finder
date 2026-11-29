"""Import public researcher profiles without creating user accounts.

python -m app.scripts.import_directory --provider orcid --ids-file ids.txt
python -m app.scripts.import_directory --query 'keyword:"machine learning"' --limit 100
python -m app.scripts.import_directory --provider scopus --ids-file scopus_ids.txt

A bare public identifier does NOT establish ownership of a platform account.
"""
import argparse
from pathlib import Path
from sqlalchemy import select
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import Researcher
from app.services.academic import merge_publications, refresh_nlp
from app.services.providers import ProviderClient, ProviderError, validate_id


def search_orcids(query, limit):
    ids = []
    with ProviderClient(get_settings()) as client:
        start = 0
        while len(ids) < limit:
            data = client.request('GET', client.orcid_api + '/expanded-search/', headers=client.orcid_headers(), params={'q': query, 'start': start, 'rows': min(50, limit-len(ids))})
            results = data.get('expanded-result') or []
            if not results:
                break
            ids.extend(item['orcid-id'] for item in results if item.get('orcid-id'))
            start += len(results)
    return list(dict.fromkeys(ids))[:limit]


def import_one(provider, external_id):
    external_id = validate_id(provider, external_id)
    with ProviderClient(get_settings()) as client:
        name = client.orcid_person(external_id) if provider == 'orcid' else client.scopus_person(external_id)
        batch = client.orcid_publications(external_id) if provider == 'orcid' else client.scopus_publications(external_id)
    with SessionLocal() as db:
        # Portable JSON lookup for this small directory. IDs are not guessed.
        row = next((r for r in db.scalars(select(Researcher).where(Researcher.user_id.is_(None), Researcher.is_demo.is_(False))) if any(i['provider'] == provider and i['externalId'] == external_id for i in r.source_identifiers)), None)
        if row is None:
            row = Researcher(name=name or f'{provider.upper()} researcher {external_id}', institution='', department='Affiliation not imported', areas=[], publications=[], expertise='', bio='Public academic metadata imported from ' + provider.upper() + '.', is_demo=False, source_identifiers=[])
            db.add(row)
        row.source_identifiers = [{'provider': provider, 'externalId': external_id, 'ownershipVerified': False, 'recordFound': True, 'lastImportAt': None}]
        row.publications = merge_publications(row.publications, batch.publications)
        refresh_nlp(row)
        db.commit()
    return len(batch.publications), batch.warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider', choices=['orcid', 'scopus'], default='orcid')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--ids-file', type=Path)
    group.add_argument('--query', help='ORCID public search query (requires appropriate API access)')
    parser.add_argument('--limit', type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.limit <= 500:
        parser.error('--limit must be between 1 and 500')
    if args.query and args.provider != 'orcid':
        parser.error('--query is supported for ORCID only; use an IDs file for Scopus')
    ids = search_orcids(args.query, args.limit) if args.query else [s.strip() for s in args.ids_file.read_text().splitlines() if s.strip() and not s.startswith('#')][:args.limit]
    successful = 0
    for external_id in dict.fromkeys(ids):
        try:
            count, warnings = import_one(args.provider, external_id)
            successful += 1
            print(f'{external_id}: {count} publications; {len(warnings)} warnings')
            for warning in warnings:
                print('  ' + warning)
        except (ProviderError, ValueError) as exc:
            print(f'{external_id}: failed: {exc}')
    print(f'Imported {successful}/{len(ids)} public researcher profiles. No user accounts created.')


if __name__ == '__main__':
    main()
