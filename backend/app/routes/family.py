from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import FamilyMember
from ..serializers import family_dict
from ..config import PHOTOS_DIR
from ..audit import log

router = APIRouter()


@router.get("/api/family")
def list_family(session: Session = Depends(get_session)):
    members = session.query(FamilyMember).order_by(FamilyMember.id).all()
    return [family_dict(m) for m in members]


@router.post("/api/family/{family_id}/photo")
async def upload_photo(family_id: int, file: UploadFile = File(...), session: Session = Depends(get_session)):
    member = session.get(FamilyMember, family_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Family member not found")
    suffix = file.filename.split(".")[-1] if file.filename and "." in file.filename else "jpg"
    path = PHOTOS_DIR / f"family_{family_id}.{suffix}"
    content = await file.read()
    path.write_bytes(content)
    member.photo_path = str(path)
    session.commit()
    log(session, actor="caregiver", action="family.photo_upload", details={"id": family_id})
    return family_dict(member)


@router.get("/api/family/{family_id}/photo")
def get_photo(family_id: int, session: Session = Depends(get_session)):
    member = session.get(FamilyMember, family_id)
    if member is None or not member.photo_path:
        raise HTTPException(status_code=404, detail="Photo not found")
    media_type = "image/svg+xml" if member.photo_path.endswith(".svg") else None
    return FileResponse(member.photo_path, media_type=media_type)
