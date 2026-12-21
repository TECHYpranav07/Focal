"""Fetch OpenCV Zoo models and their licenses at build time or for local development."""
import hashlib
import os
from pathlib import Path
from urllib.request import urlopen

MODELS = {
    "face_detection_yunet_2023mar": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    "face_recognition_sface_2021dec": "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
}


def download():
    target = Path(os.getenv("FOCAL_MODEL_DIR", "onnx_models"))
    target.mkdir(parents=True, exist_ok=True)
    for name, digest in MODELS.items():
        folder = name.rsplit("_", 1)[0]
        base = f"opencv/opencv_zoo/main/models/{folder}"
        with urlopen(f"https://media.githubusercontent.com/media/{base}/{name}.onnx", timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Invalid model checksum for {name}")
        with urlopen(f"https://raw.githubusercontent.com/{base}/LICENSE", timeout=30) as response:
            (target / f"{folder}.LICENSE").write_bytes(response.read())
        (target / f"{name}.onnx").write_bytes(data)


if __name__ == "__main__":
    download()
