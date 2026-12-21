import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.models import Event, Photo, Selfie, User
from app.services import event_service, photo_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/uploads", tags=["Media"])


@router.get("/photos/{filename}", response_class=FileResponse)
async def serve_photo(
    filename: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    thumb: bool = False,
):
    """Apply the same visibility rules as the event photo list."""
    event_id = await db.scalar(select(Photo.event_id).where(Photo.filename == filename))
    if event_id is None:
        raise HTTPException(404, "Photo not found")
    member = await event_service.verify_membership(event_id, current_user.id, db)
    photo = await db.scalar(photo_service.visible_photos(member).where(Photo.filename == filename))
    if photo is None:
        raise HTTPException(403, "You do not have permission to view this photo")

    # Resolve safe path
    file_path = Path(photo.file_path)
    if thumb:
        preview = photo_service.thumbnail_path(file_path)
        if preview.is_file():
            return FileResponse(str(preview), media_type="image/webp")
    if not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found on disk",
        )

    return FileResponse(str(file_path))


@router.get("/selfies/{filename}", response_class=FileResponse)
async def serve_selfie(
    filename: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Serve a user's selfie, only if the user owns the selfie or is the event host."""
    # Find the selfie in the database
    result = await db.execute(select(Selfie).where(Selfie.filename == filename))
    selfie = result.scalar_one_or_none()
    if selfie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selfie not found",
        )

    if selfie.user_id != current_user.id:
        host_id = await db.scalar(select(Event.host_id).where(Event.id == selfie.event_id))
        if host_id != current_user.id:
            raise HTTPException(403, "You do not have permission to view this selfie")

    # Resolve safe path
    file_path = Path(selfie.file_path)
    if not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found on disk",
        )

    return FileResponse(str(file_path))
