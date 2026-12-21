import asyncio
import os

# Bound native thread pools on small CPU hosts.
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from sqlalchemy import inspect, text
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine
from app.services.inference import represent, stop_worker

# Import all models so they are registered with Base.metadata
from app.models import models as _models  # noqa: F401

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup / shutdown lifecycle."""
    # ── Startup ──────────────────────────────────────────────────────────
    logger.info("Creating upload directories...")
    Path(settings.photos_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.selfies_dir).mkdir(parents=True, exist_ok=True)

    logger.info("Creating database tables...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        columns = await conn.run_sync(lambda sync: inspect(sync).get_columns("face_embeddings"))
        if not any(column["name"] == "clothing_hist" for column in columns):
            binary_type = "BYTEA" if conn.dialect.name == "postgresql" else "BLOB"
            await conn.execute(text(f"ALTER TABLE face_embeddings ADD COLUMN clothing_hist {binary_type}"))
            logger.info("Added clothing_hist column to face_embeddings")

    async def warmup():
        try:
            await represent(None, settings.RECOGNITION_MODEL, settings.DETECTOR_BACKEND)
        except Exception:
            logger.exception("Face warmup failed, will retry on demand")

    # Keep health checks available during cold ONNX initialization.
    warmup_task = asyncio.create_task(warmup())
    logger.info("Focal backend is ready!")
    try:
        yield
    finally:
        logger.info("Shutting down...")
        warmup_task.cancel()
        await asyncio.gather(warmup_task, return_exceptions=True)
        await stop_worker()
        await engine.dispose()


app = FastAPI(
    title="Focal API",
    description="AI-powered photo distribution — sort group photos to the right people using face recognition.",
    version="2.0.0",
    lifespan=lifespan,
)

# ── CORS ─────────────────────────────────────────────────────────────────────
origins = [
    "http://localhost:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
    "http://localhost:8081",
    "http://127.0.0.1:8081",
]
if settings.CORS_ORIGINS:
    if settings.CORS_ORIGINS.strip() == "*":
        origins = ["*"]
    else:
        additional = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
        origins.extend(additional)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Auth-gated Media routes (serve uploaded photos / selfies securely) ───────
from app.api.v1.endpoints import media
app.include_router(media.router)

# ── API Routes ───────────────────────────────────────────────────────────────
app.include_router(api_router)


@app.get("/", tags=["Health"])
async def root():
    return {
        "app": "Focal API",
        "version": "2.0.0",
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy"}
