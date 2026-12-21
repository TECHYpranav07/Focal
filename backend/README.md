---
title: Focal Backend
emoji: 📸
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# Focal backend v2

```mermaid
flowchart LR
    B["Browser · Vercel SPA"] -->|HTTPS + JWT| API
    subgraph HF["Hugging Face Space · Docker · 2 vCPU / 16 GB"]
        API["FastAPI · port 7860"] -->|background task| M["NumPy matching"]
        API -->|selfie| W["Supervised OpenCV worker"]
        M -->|photo path| W
        W --> Y["YuNet detection + landmarks"]
        Y --> S["SFace alignment + 128-D features"]
        S -->|normalized vectors| M
        API --> F["Originals + WebP previews"]
        W -->|read| F
    end
    API <-->|membership, galleries, progress| DB["Supabase Postgres"]
    M -->|commit per photo| DB
```

## Build and run

Build from this directory with `docker build -t focal-backend .`. The image downloads roughly 39 MB of ONNX weights and the upstream [YuNet MIT](https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/LICENSE) and [SFace Apache-2.0](https://github.com/opencv/opencv_zoo/blob/main/models/face_recognition_sface/LICENSE) licenses. SHA-256 checks reject corrupt weights and Git LFS pointers. As the runtime user, `RUN --network=none` runs both forward passes and checks the SFace output. Runtime inference needs no model downloads.

For local development with Python 3.10–3.12, run these commands from this directory.

```sh
python -m pip install -r requirements.txt
python download_models.py
python -m app.services.inference --check
python -m unittest discover -s tests -v
```

Set a stable `SECRET_KEY`, then run `python run.py`. Set `DATABASE_URL` to Supabase Postgres in production and `CORS_ORIGINS` to the Vercel origin. Docker defaults to SQLite for local use. Mount persistent storage writable by UID 10001 at `UPLOAD_DIR` (default in Docker is `/app/uploads`). Database rows alone cannot restore original photos or selfies.

## Processing and delivery

- Run one API process per Space. A lock serializes inference over JSON pipes. A failed or timed-out worker is replaced on the next request. OpenCV and BLAS each use one thread. Duplicate processing requests for the same event are coalesced within that process. Jobs live in memory. After a restart the host can trigger processing again.
- The worker applies EXIF orientation, limits the long side to 1600 px for photos or 960 px for selfies, and maps boxes back to oriented original coordinates. YuNet detections need both sides at least 24 px at detection scale and confidence at least 0.55. A selfie must contain exactly one qualifying face. SFace aligns from landmarks and produces a unit vector stored as 128 float32 values (512 bytes).
- NumPy scores each user with 65% best selfie cosine and 35% cosine to the normalized mean. A score of 0.40 qualifies. Scores from 0.35 to below 0.40 require two selfie rows each scoring at least 0.35. A lead below 0.04 over the second-highest user score rejects the face before assignment. Each face proposes only its top user. Descending scores win conflicts within a photo. Clothing has zero weight. Validate these starting thresholds against representative event photos before rollout.
- A host starts processing with `POST /api/v1/events/{event_id}/process`. Each new photo commits its boxes, matches and status together. Poll `GET /api/v1/events/{event_id}/process/status`. Reruns rescore completed SFace photos against current selfies. ORM reads explicitly load the event host or photo face details when required.
- `GET /uploads/photos/{filename}?thumb=1` checks the same permissions as the original and falls back to it when the 480 px WebP preview is missing. Uploads continue if preview generation fails.

## Upgrading existing events

Remove old model and threshold overrides or set `RECOGNITION_MODEL=SFace`, `DETECTOR_BACKEND=yunet`, `SIMILARITY_THRESHOLD=0.40`, `FALLBACK_THRESHOLD=0.35` and `MATCH_MARGIN=0.04`. Startup no longer resets data. Legacy 512-dimensional ArcFace vectors are skipped with warnings. Existing legacy-only photo matches remain visible under existing permissions. For a clean cutover, enroll new selfies and re-upload originals into a new event, or plan a backed-up per-event reindex from retained originals. No automatic backfill runs.
