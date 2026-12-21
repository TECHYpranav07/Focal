"""Exercise service behavior without a database, secrets or a native model."""
import importlib
import sys
import unittest
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
from PIL import Image

from app.utils.similarity import embedding_to_bytes


def isolated_service(name):
    # Never import the deployment settings or connect to an application database.
    modules = {key: MagicMock() for key in (
        "sqlalchemy", "sqlalchemy.ext.asyncio", "app.models.models", "app.core.config",
        "fastapi", "starlette.concurrency",
    )}
    with patch.dict(sys.modules, modules):
        return importlib.import_module(f"app.services.{name}")


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_each_commit_exposes_a_complete_photo_with_its_match(self):
        service = isolated_service("face_service")
        service.settings = SimpleNamespace(SIMILARITY_THRESHOLD=.4, FALLBACK_THRESHOLD=.35, MATCH_MARGIN=.04)
        vector = np.ones(128, dtype=np.float32)
        selfie = SimpleNamespace(embedding=embedding_to_bytes(vector), user_id=1)
        photos = [SimpleNamespace(id=i, file_path=str(i), processing_status="pending") for i in (1, 2)]
        db = MagicMock()
        db.get = AsyncMock(return_value=SimpleNamespace())
        db.execute = AsyncMock(return_value=[])
        db.scalars = AsyncMock(side_effect=[
            SimpleNamespace(all=lambda: [selfie]), [], SimpleNamespace(all=lambda: photos),
        ])
        db.begin_nested.side_effect = nullcontext
        db.flush = AsyncMock()
        snapshots = []

        async def commit():
            snapshots.append((sum(p.processing_status == "completed" for p in photos), db.add.call_count))

        db.commit = commit
        service.FaceEmbedding.side_effect = lambda **kw: SimpleNamespace(id=kw["photo_id"], **kw)
        service.extract_embeddings_from_image = AsyncMock(return_value=[{
            "facial_area": dict(x=1, y=1, w=50, h=50), "face_confidence": .9, "embedding": vector,
        }])
        result = await service.match_faces_for_event(1, db)
        self.assertIn((1, 1), snapshots)
        self.assertEqual(snapshots[-1], (2, 2))
        self.assertEqual(result["matches_created"], 2)

    def test_thumbnail_orientation_size_and_nonfatal_failure(self):
        service = isolated_service("photo_service")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "photo.jpg"
            exif = Image.Exif()
            exif[274] = 6
            Image.new("RGB", (1000, 500)).save(path, exif=exif)
            service._save_thumbnail(path)
            with Image.open(service.thumbnail_path(path)) as preview:
                self.assertEqual(preview.format, "WEBP")
                self.assertEqual(preview.size, (240, 480))
            with self.assertLogs(service.logger, level="WARNING"):
                service._save_thumbnail(path.with_name("missing.jpg"))
