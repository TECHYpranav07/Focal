"""Event processing and progressive, per-photo SFace assignment."""
import logging
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.models import Event, FaceEmbedding, Match, Photo, Selfie
from app.services.inference import represent
from app.services.matching import EMBEDDING_BYTES, MemberIndex
from app.utils.similarity import embedding_to_bytes

logger = logging.getLogger(__name__)


async def extract_embeddings_from_image(image_path: str, *, selfie: bool = False) -> list[dict]:
    return await represent(image_path, settings.RECOGNITION_MODEL, settings.DETECTOR_BACKEND, selfie)


async def process_photo_embeddings(photo: Photo, db: AsyncSession) -> list[FaceEmbedding]:
    faces = []
    for data in await extract_embeddings_from_image(photo.file_path):
        area = data["facial_area"]
        faces.append(FaceEmbedding(
            photo_id=photo.id,
            embedding=embedding_to_bytes(data["embedding"]),
            bbox_x=area["x"], bbox_y=area["y"], bbox_w=area["w"], bbox_h=area["h"],
            detection_confidence=data["face_confidence"],
        ))
    db.add_all(faces)
    photo.face_count = len(faces)
    await db.flush()
    return faces


async def _sync_matches(db, index, event_id, photo_id, faces, existing=()):
    """Reconcile reruns when new selfies change a winner or introduce ambiguity."""
    assignments = index.assign(
        faces, high=settings.SIMILARITY_THRESHOLD,
        fallback=settings.FALLBACK_THRESHOLD, margin=settings.MATCH_MARGIN,
    )
    for match in existing:
        winner = assignments.get(match.face_embedding_id)
        if winner and winner[0] == match.user_id:
            match.similarity_score = winner[1]
            del assignments[match.face_embedding_id]
        else:
            await db.delete(match)
    for face_id, (user_id, score) in assignments.items():
        db.add(Match(
            event_id=event_id, photo_id=photo_id, user_id=user_id,
            face_embedding_id=face_id, similarity_score=score,
        ))
    return len(assignments)


async def match_faces_for_event(event_id: int, db: AsyncSession) -> dict:
    event = await db.get(Event, event_id)
    if event is None:
        raise ValueError(f"Event {event_id} not found")

    selfies = (await db.scalars(select(Selfie).where(Selfie.event_id == event_id))).all()
    for selfie in selfies:
        if selfie.embedding is None:
            faces = await extract_embeddings_from_image(selfie.file_path, selfie=True)
            if len(faces) == 1:
                selfie.embedding = embedding_to_bytes(faces[0]["embedding"])
            else:
                logger.warning("Skipping selfie %s with %d faces", selfie.id, len(faces))
    index = MemberIndex(s for s in selfies if s.embedding is not None)

    # Fetch only scoring inputs, without loading the photo graph or binary histograms.
    completed = await db.execute(
        select(FaceEmbedding.photo_id, FaceEmbedding.id, FaceEmbedding.embedding)
        .join(Photo, Photo.id == FaceEmbedding.photo_id)
        .where(Photo.event_id == event_id, Photo.processing_status == "completed")
        .order_by(FaceEmbedding.id)
    )
    by_photo = defaultdict(list)
    for face in completed:
        by_photo[face.photo_id].append(face)
    existing = defaultdict(list)
    for match in await db.scalars(select(Match).where(Match.event_id == event_id)):
        existing[match.photo_id].append(match)

    created = 0
    for photo_id, faces in by_photo.items():
        # Leave legacy-only photos untouched until originals can be reprocessed.
        if index.users and any(len(f.embedding) == EMBEDDING_BYTES for f in faces):
            created += await _sync_matches(db, index, event_id, photo_id, faces, existing[photo_id])
        else:
            logger.warning("Skipping photo %s without compatible face/selfie vectors", photo_id)

    pending = (await db.scalars(
        select(Photo).where(Photo.event_id == event_id, Photo.processing_status.in_(["pending", "failed"]))
        .order_by(Photo.id)
    )).all()
    await db.commit()
    total_faces = 0
    for photo in pending:
        try:
            async with db.begin_nested():
                faces = await process_photo_embeddings(photo, db)
                count = await _sync_matches(db, index, event_id, photo.id, faces, existing[photo.id])
                photo.processing_status = "completed"
        except Exception:
            logger.exception("Failed to process photo for event %s", event_id)
            await db.refresh(photo)
            photo.processing_status = "failed"
        else:
            total_faces += len(faces)
            created += count
        # Publish the boxes, matches and completion flag atomically to polling clients.
        await db.commit()

    if index.users:
        event.status = "completed"
    await db.commit()
    return {
        "event_id": event_id,
        "photos_processed": len(pending),
        "faces_detected": total_faces,
        "matches_created": created,
        "message": "Processing complete" if index.users else "No selfie embeddings available for matching",
    }


async def get_processing_status(event_id: int, db: AsyncSession) -> dict:
    """Return a summary of processing progress for the event."""
    # One snapshot keeps counts consistent while the worker commits photos.
    photo_ids = select(Photo.id).where(Photo.event_id == event_id)
    counts = await db.execute(
        select(
            func.count(Photo.id),
            func.count(Photo.id).filter(Photo.processing_status == "completed"),
            select(func.count(FaceEmbedding.id))
            .where(FaceEmbedding.photo_id.in_(photo_ids)).scalar_subquery(),
            select(func.count(Match.id)).where(Match.event_id == event_id).scalar_subquery(),
        ).where(Photo.event_id == event_id)
    )
    total_photos, processed_photos, total_faces, total_matches = counts.one()

    # Determine overall status
    if total_photos == 0:
        overall_status = "no_photos"
    elif processed_photos == total_photos:
        overall_status = "completed"
    elif processed_photos > 0:
        overall_status = "processing"
    else:
        overall_status = "pending"

    return {
        "event_id": event_id,
        "status": overall_status,
        "total_photos": total_photos,
        "processed_photos": processed_photos,
        "total_faces_detected": total_faces,
        "total_matches": total_matches,
    }
