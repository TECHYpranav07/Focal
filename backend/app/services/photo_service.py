import asyncio
import logging
import uuid
from io import BytesIO
from struct import error as StructError
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageOps
from starlette.concurrency import run_in_threadpool
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.models import EventMember, Match, Photo, Selfie

logger = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 15 * 1024 * 1024
IMAGE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}


def _verify_image(content: bytes, expected: str) -> None:
    try:
        with Image.open(BytesIO(content), formats=[expected]) as image:
            image.verify()
    except (OSError, ValueError, SyntaxError, StructError, Image.DecompressionBombError) as exc:
        raise HTTPException(400, "Invalid image or mismatched extension") from exc


async def _save_image(file: UploadFile, directory: Path) -> Path:
    extension = Path(file.filename or "").suffix.lower()
    if extension not in IMAGE_FORMATS:
        raise HTTPException(400, "Expected a .jpg, .jpeg, .png or .webp image")
    content = await file.read(MAX_IMAGE_BYTES + 1)
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image exceeds the 15 MB limit")
    await run_in_threadpool(_verify_image, content, IMAGE_FORMATS[extension])
    path = directory / f"{uuid.uuid4().hex}{extension}"
    await run_in_threadpool(path.write_bytes, content)
    return path


def thumbnail_path(path: Path) -> Path:
    return path.with_suffix(".thumb.webp")


def _save_thumbnail(path: Path) -> None:
    try:
        with Image.open(path) as image:
            image.thumbnail((480, 480))
            preview = ImageOps.exif_transpose(image).convert("RGB")
            buffer = BytesIO()
            preview.save(buffer, "WEBP", quality=78)
            temporary = path.with_suffix(".thumb.tmp")
            try:
                temporary.write_bytes(buffer.getvalue())
                temporary.replace(thumbnail_path(path))
            finally:
                temporary.unlink(missing_ok=True)
    except Exception:
        logger.warning("Thumbnail generation failed for %s", path.name, exc_info=True)


async def save_photos(
    event_id: int,
    user_id: int,
    files: list[UploadFile],
    db: AsyncSession,
) -> list[Photo]:
    """Save uploaded group photos to disk and create Photo records."""
    photos_dir = settings.photos_dir
    photos_dir.mkdir(parents=True, exist_ok=True)

    saved_photos: list[Photo] = []

    for file in files:
        file_path = await _save_image(file, photos_dir)

        await run_in_threadpool(_save_thumbnail, file_path)
        photo = Photo(
            face_embeddings=[],
            event_id=event_id,
            uploaded_by=user_id,
            filename=file_path.name,
            file_path=str(file_path),
            processing_status="pending",
        )
        db.add(photo)
        saved_photos.append(photo)

    await db.flush()

    return saved_photos


def visible_photos(member: EventMember):
    """Hosts see all event photos. Members see their uploads and personal matches."""
    query = select(Photo).where(Photo.event_id == member.event_id)
    if member.role == "host":
        return query
    matched = select(Match.id).where(
        Match.event_id == Photo.event_id,
        Match.photo_id == Photo.id,
        Match.user_id == member.user_id,
    ).exists()
    return query.where((Photo.uploaded_by == member.user_id) | matched)


async def save_selfies(
    event_id: int,
    user_id: int,
    files: list[UploadFile],
    db: AsyncSession,
) -> list[Selfie]:
    """Save uploaded selfies to disk, validate exactly one face is present, and store embeddings."""
    from app.services.face_service import extract_embeddings_from_image
    from app.utils.similarity import embedding_to_bytes

    selfies_dir = settings.selfies_dir
    selfies_dir.mkdir(parents=True, exist_ok=True)

    saved_selfies: list[Selfie] = []

    paths = []
    try:
        for file in files:
            file_path = await _save_image(file, selfies_dir)

            paths.append(file_path)
            try:
                faces = await extract_embeddings_from_image(str(file_path), selfie=True)
            except Exception as exc:
                logger.exception("Selfie inference failed event=%s", event_id)
                raise HTTPException(503, "Face processing unavailable, please retry") from exc
            if len(faces) == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Selfie rejected: No face detected. Please upload a clear photo of your face."
                )
            elif len(faces) > 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Selfie rejected: {len(faces)} faces detected. Selfies must contain exactly one face (no group photos)."
                )

            emb_bytes = embedding_to_bytes(faces[0]["embedding"])

            selfie = Selfie(
                event_id=event_id,
                user_id=user_id,
                filename=file_path.name,
                file_path=str(file_path),
                embedding=emb_bytes,
            )
            db.add(selfie)
            saved_selfies.append(selfie)

        # Flush supplies IDs and Python defaults. Avoid refreshing relationship graphs.
        await db.flush()
        result = await db.execute(
            update(EventMember)
            .where(EventMember.event_id == event_id, EventMember.user_id == user_id)
            .values(selfies_uploaded=EventMember.selfies_uploaded + len(saved_selfies))
        )
        if result.rowcount != 1:
            raise HTTPException(403, "You are not a member of this event")
        return saved_selfies
    except (Exception, asyncio.CancelledError):
        for path in paths:
            path.unlink(missing_ok=True)
        raise


async def get_event_selfies(
    event_id: int, user_id: int, db: AsyncSession
) -> list[Selfie]:
    """Get all selfies for a user in an event."""
    result = await db.execute(
        select(Selfie).where(
            Selfie.event_id == event_id,
            Selfie.user_id == user_id,
        ).order_by(Selfie.created_at.desc())
    )
    return list(result.scalars().all())
