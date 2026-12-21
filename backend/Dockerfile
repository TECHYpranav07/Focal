FROM python:3.10-slim

# Prevent Python from writing .pyc files and enable unbuffered logging
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV DEBIAN_FRONTEND=noninteractive
ENV DEEPFACE_HOME=/home/focal
ENV MALLOC_ARENA_MAX=2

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
    pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home --uid 10001 focal && mkdir -p /app/uploads && chown focal:focal /app/uploads
ENV DATABASE_URL=sqlite+aiosqlite:////app/uploads/focal.db

# Pre-download DeepFace model weights during build to prevent runtime download overhead and OOM crashes
RUN apt-get update && apt-get install -y --no-install-recommends wget ca-certificates && \
    mkdir -p /home/focal/.deepface/weights && \
    wget -q https://github.com/serengil/deepface_models/releases/download/v1.0/arcface_weights.h5 -O /home/focal/.deepface/weights/arcface_weights.h5 && \
    wget -q https://github.com/serengil/deepface_models/releases/download/v1.0/retinaface.h5 -O /home/focal/.deepface/weights/retinaface.h5 && \
    wget -q https://github.com/opencv/opencv_3rdparty/raw/dnn_samples_face_detector_20170830/res10_300x300_ssd_iter_140000.caffemodel -O /home/focal/.deepface/weights/res10_300x300_ssd_iter_140000.caffemodel && \
    wget -q https://github.com/opencv/opencv/raw/3.4.0/samples/dnn/face_detector/deploy.prototxt -O /home/focal/.deepface/weights/deploy.prototxt && \
    wget -q https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx -O /home/focal/.deepface/weights/face_detection_yunet_2023mar.onnx && \
    chown -R focal:focal /home/focal/.deepface && \
    apt-get purge -y wget && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

# Copy backend source code
COPY . /app/
USER focal

# Expose backend API port
EXPOSE 7860

# Run FastAPI backend app via run.py
CMD ["python", "run.py"]
