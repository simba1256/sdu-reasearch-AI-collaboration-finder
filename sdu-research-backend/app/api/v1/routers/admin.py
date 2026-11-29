from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.db.session import get_db
from app.models import AcademicIdentity, Researcher, User
from app.repositories.researchers import list_researchers
from app.services.academic import import_publications, refresh_external_orcid

router = APIRouter(prefix="/admin", tags=["administration"], dependencies=[Depends(require_admin)])


@router.get("/academic-refresh")
def available_profiles(db: Session = Depends(get_db)):
    identities = {item.user_id: item for item in db.scalars(select(AcademicIdentity).where(AcademicIdentity.provider == "orcid"))}
    result = []
    for row in list_researchers(db):
        if row.user_id is None:
            link = next((item for item in row.source_identifiers or [] if item.get("provider") == "orcid"), None)
            if link:
                result.append({"id": row.id, "name": row.name, "orcid": link["externalId"], "lastRefreshedAt": link.get("lastImportAt")})
        elif row.user_id in identities:
            link = identities[row.user_id]
            result.append({"id": row.id, "name": row.name, "orcid": link.external_id, "lastRefreshedAt": link.last_import_at})
    return sorted(result, key=lambda item: (item["name"].casefold(), item["id"]))


@router.post("/academic-refresh/{researcher_id}")
def refresh(researcher_id: int, db: Session = Depends(get_db)):
    row = db.get(Researcher, researcher_id)
    if row is None or row.is_demo:
        raise HTTPException(404, "Researcher not found")
    if row.user_id is not None:
        user = db.get(User, row.user_id)
        if user is None:
            raise HTTPException(404, "Researcher not found")
        result = import_publications(db, user, "orcid")
        if result["status"] == "failed":
            raise HTTPException(502, "ORCID could not be refreshed. Existing publications were kept.")
        return {"importedCount": result["importedCount"], "partial": result["status"] == "partial"}
    result = refresh_external_orcid(db, row)
    return {"importedCount": result["importedCount"], "partial": bool(result["warnings"])}
