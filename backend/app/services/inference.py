"""One warm, replaceable ONNX process per API worker."""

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


class Pipeline:
    def __init__(self):
        import cv2

        cv2.setNumThreads(1)
        root = Path(os.getenv("FOCAL_MODEL_DIR", "onnx_models"))
        self.detector = cv2.FaceDetectorYN.create(
            str(root / "face_detection_yunet_2023mar.onnx"), "", (320, 320), 0.55, 0.3
        )
        self.recognizer = cv2.FaceRecognizerSF.create(
            str(root / "face_recognition_sface_2021dec.onnx"), ""
        )

    def _feature(self, aligned):
        import numpy as np

        vector = self.recognizer.feature(aligned).reshape(-1).astype(np.float32)
        norm = np.linalg.norm(vector)
        if vector.size != 128 or not np.isfinite(norm) or norm <= 0:
            raise ValueError("Invalid SFace feature")
        return vector / norm

    def warmup(self):
        import numpy as np

        self.detector.setInputSize((320, 320))
        self.detector.detect(np.zeros((320, 320, 3), np.uint8))
        self._feature(np.zeros((112, 112, 3), np.uint8))

    def faces(self, path, selfie):
        import cv2
        import numpy as np
        from PIL import Image, ImageOps

        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
        width, height = image.size
        limit = 960 if selfie else 1600
        image.thumbnail((limit, limit))
        w, h = image.size
        if min(w, h) < 24:
            return []
        bgr = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
        self.detector.setInputSize((w, h))
        _, rows = self.detector.detect(bgr)
        faces = []
        if rows is None:
            return faces
        for row in rows:
            x, y, bw, bh = row[:4]
            score = float(row[-1])
            left, top = max(0, round(x)), max(0, round(y))
            right, bottom = min(w, round(x + bw)), min(h, round(y + bh))
            if score < 0.55 or min(bw, bh, right - left, bottom - top) < 24:
                continue
            aligned = self.recognizer.alignCrop(bgr, row)
            faces.append({
                "embedding": self._feature(aligned).tolist(),
                "face_confidence": score,
                "facial_area": {
                    "x": round(left * width / w), "y": round(top * height / h),
                    "w": round(right * width / w) - round(left * width / w),
                    "h": round(bottom * height / h) - round(top * height / h),
                },
            })
        return faces


def _run():
    # Keep native library output off the JSON response channel.
    output = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)
    pipeline = Pipeline()
    if sys.argv[1:] == ["--check"]:
        pipeline.warmup()
        return
    for line in sys.stdin:
        path, model, detector, selfie = json.loads(line)
        if (model, detector) != ("SFace", "yunet"):
            raise ValueError("Expected RECOGNITION_MODEL=SFace and DETECTOR_BACKEND=yunet")
        if path is None:
            pipeline.warmup()
            faces = []
        else:
            faces = pipeline.faces(path, selfie)
        print(json.dumps(faces), file=output, flush=True)


if __name__ == "__main__":
    _run()
