"""Load a snapshot of public ORCID profiles into the research directory."""

import argparse
import json
from pathlib import Path

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import AcademicIdentity, Researcher
from app.services.academic import merge_publications, refresh_nlp
from app.services.providers import validate_id


def import_catalog(path: Path) -> tuple[int, int, int]:
    profiles = json.loads(path.read_text(encoding="utf-8"))
    added = updated = skipped = 0
    with SessionLocal.begin() as db:
        linked_ids = set(db.scalars(select(AcademicIdentity.external_id).where(AcademicIdentity.provider == "orcid")))
        external_profiles = db.scalars(select(Researcher).where(
            Researcher.user_id.is_(None), Researcher.is_demo.is_(False),
        ).order_by(Researcher.id))
        by_id = {}
        for row in external_profiles:
            for identity in row.source_identifiers or []:
                if identity.get("provider") == "orcid":
                    by_id.setdefault(identity["externalId"], row)

        for item in profiles:
            orcid = validate_id("orcid", item["orcid"])
            if orcid in linked_ids:
                skipped += 1
                continue

            row = by_id.get(orcid)
            if row is None:
                row = Researcher(
                    name=item["name"], institution=item["institution"], department=item["department"],
                    bio=item["bio"], areas=[], expertise="", publications=[], is_demo=False,
                    source_identifiers=[{
                        "provider": "orcid", "externalId": orcid,
                        "ownershipVerified": False, "recordFound": True,
                    }],
                )
                db.add(row)
                by_id[orcid] = row
                added += 1
            else:
                updated += 1

            # Prefer data from later imports when it already exists on a record.
            row.publications = merge_publications(item["publications"], row.publications)
            refresh_nlp(row)
    return added, updated, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    args = parser.parse_args()
    added, updated, skipped = import_catalog(args.catalog)
    print(f"Added: {added}. Existing public profiles processed: {updated}. Linked accounts skipped: {skipped}.")


if __name__ == "__main__":
    main()
