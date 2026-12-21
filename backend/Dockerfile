FROM python:3.10-slim

# Prevent Python from writing .pyc files and enable unbuffered logging
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV DEBIAN_FRONTEND=noninteractive
ENV DEEPFACE_HOME=/home/focal FOCAL_OFFLINE_MODELS=1
ENV MALLOC_ARENA_MAX=2 \
    TF_ENABLE_ONEDNN_OPTS=0 TF_USE_LEGACY_KERAS=1 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1

WORKDIR /app

# Install system dependencies required for OpenCV, TensorFlow, and Python packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    cmake \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Install python requirements
COPY requirements.txt /app/
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    pip uninstall -y opencv-python && \
    pip install --no-cache-dir --no-deps opencv-python-headless==4.9.0.80

RUN useradd --create-home --uid 10001 focal && mkdir -p /app/uploads && chown focal:focal /app/uploads
ENV DATABASE_URL=sqlite+aiosqlite:////app/uploads/focal.db

# Pre-download DeepFace model weights during build to prevent runtime download overhead and OOM crashes
RUN apt-get update && apt-get install -y --no-install-recommends wget ca-certificates && \
    mkdir -p /home/focal/.deepface/weights && \
    wget -q https://github.com/serengil/deepface_models/releases/download/v1.0/arcface_weights.h5 -O /home/focal/.deepface/weights/arcface_weights.h5 && \
    wget -q https://github.com/opencv/opencv_3rdparty/raw/dnn_samples_face_detector_20170830/res10_300x300_ssd_iter_140000.caffemodel -O /home/focal/.deepface/weights/res10_300x300_ssd_iter_140000.caffemodel && \
    wget -q https://github.com/opencv/opencv/raw/3.4.0/samples/dnn/face_detector/deploy.prototxt -O /home/focal/.deepface/weights/deploy.prototxt && \
    chown -R focal:focal /home/focal/.deepface && \
    apt-get purge -y wget && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

# Copy backend source code
COPY . /app/
USER focal

# Exercise the bundled Haar cascades and ArcFace forward pass offline as the runtime user.
RUN --network=none python -c "import cv2, numpy as np; from deepface import DeepFace; \
    assert cv2.__version__ == '4.9.0' and np.__version__ == '1.26.4'; \
    assert all(not cv2.CascadeClassifier(cv2.data.haarcascades + name).empty() for name in ('haarcascade_frontalface_default.xml', 'haarcascade_eye.xml')); \
    faces = DeepFace.represent(img_path=np.zeros((224,224,3), dtype=np.uint8), model_name='ArcFace', detector_backend='opencv', enforce_detection=False); \
    assert len(faces[0]['embedding']) == 512" > /tmp/face-check.log 2>&1 \
    || { cat /tmp/face-check.log; exit 1; }; \
    cat /tmp/face-check.log && ! grep -q 'compiled against NumPy C-API' /tmp/face-check.log

# Expose backend API port
EXPOSE 7860

# Run FastAPI backend app via run.py
CMD ["python", "run.py"]
