# syntax=docker/dockerfile:1
FROM python:3.10-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MALLOC_ARENA_MAX=2 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    FOCAL_MODEL_DIR=/opt/focal-models \
    DATABASE_URL=sqlite+aiosqlite:////app/uploads/focal.db

WORKDIR /app
COPY download_models.py ./
RUN python download_models.py
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --create-home --uid 10001 focal && mkdir -p uploads && chown focal:focal uploads
COPY app ./app
COPY run.py ./
USER focal
RUN --network=none python -m app.services.inference --check
EXPOSE 7860
CMD ["python", "run.py"]
