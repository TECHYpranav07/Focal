"""One warm, replaceable DeepFace process per API worker."""

import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from time import monotonic

logger = logging.getLogger(__name__)
_INFERENCE_TIMEOUT = 25
_lock = asyncio.Lock()
_worker: asyncio.subprocess.Process | None = None


async def stop_worker():
    global _worker
    process, _worker = _worker, None
    if process is not None and process.returncode is None:
        try:
            process.kill()
        except ProcessLookupError:
            pass
        await asyncio.wait_for(process.communicate(), timeout=3)


async def represent(path: str | None, model: str, detector: str, selfie: bool = False):
    """None warms both models. Bound queue time separately from native execution."""
    global _worker
    started = monotonic()
    logger.info("Inference queued detector=%s warmup=%s", detector, path is None)
    await asyncio.wait_for(_lock.acquire(), timeout=10)
    try:
        if _worker is None or _worker.returncode is not None:
            _worker = await asyncio.create_subprocess_exec(
                sys.executable, "-m", "app.services.inference",
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                limit=16 * 1024 * 1024,
            )
        _worker.stdin.write((json.dumps([path, model, detector, selfie]) + "\n").encode())
        response = await asyncio.wait_for(_worker.stdout.readline(), 60 if path is None else _INFERENCE_TIMEOUT)
        if not response:
            raise RuntimeError("Inference worker exited without a response")
        faces = json.loads(response)
        logger.info("Inference complete detector=%s elapsed=%.3fs", detector, monotonic() - started)
        return faces
    except (Exception, asyncio.CancelledError):
        logger.exception("Inference interrupted detector=%s elapsed=%.3fs", detector, monotonic() - started)
        await stop_worker()
        raise
    finally:
        _lock.release()


def _run():
    # Reserve the original stdout for responses, including during native imports.
    output = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)
    logging.basicConfig(level=logging.INFO)
    import cv2
    import numpy as np
    from deepface import DeepFace

    cv2.setNumThreads(1)
    for line in sys.stdin:
        path, model, detector, selfie = json.loads(line)
        started = monotonic()
        logger.info("DeepFace.represent start model=%s detector=%s warmup=%s", model, detector, path is None)
        if os.getenv("FOCAL_OFFLINE_MODELS") == "1":
            weights = Path(os.environ["DEEPFACE_HOME"]) / ".deepface/weights/arcface_weights.h5"
            if (model, detector) != ("ArcFace", "opencv") or not weights.is_file():
                raise RuntimeError("Offline image requires bundled ArcFace weights and opencv detector")
        image = path
        if path is None:
            image = np.zeros((224, 224, 3), dtype=np.uint8)
        elif selfie:
            image = cv2.imread(path)
            if image is None:
                raise ValueError("Cannot decode selfie")
            scale = 800 / max(image.shape[:2])
            if scale < 1:
                size = tuple(max(1, round(dim * scale)) for dim in image.shape[1::-1])
                image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
        try:
            faces = DeepFace.represent(
                img_path=image, model_name=model, detector_backend=detector,
                enforce_detection=path is not None,
            )
        except ValueError as exc:
            if not str(exc).startswith("Face could not be detected"):
                raise
            faces = []
        # Haar opencv misses angled, glasses, or dimly lit faces; fall back to bundled DNN SSD.
        if path is not None and not faces and detector == "opencv":
            weights_dir = Path(os.environ.get("DEEPFACE_HOME", str(Path.home()))) / ".deepface/weights"
            ssd_model = weights_dir / "res10_300x300_ssd_iter_140000.caffemodel"
            ssd_proto = weights_dir / "deploy.prototxt"
            if ssd_model.is_file() and ssd_proto.is_file():
                logger.info("DeepFace.represent retrying with bundled ssd detector")
                try:
                    faces = DeepFace.represent(
                        img_path=image, model_name=model, detector_backend="ssd",
                        enforce_detection=True,
                    )
                    detector = "ssd"
                except ValueError as exc:
                    if not str(exc).startswith("Face could not be detected"):
                        raise
                    faces = []
        logger.info("DeepFace.represent end detector=%s faces=%d elapsed=%.3fs",
                    detector, len(faces), monotonic() - started)
        print(json.dumps(faces, default=lambda value: value.tolist()), file=output, flush=True)


if __name__ == "__main__":
    _run()
