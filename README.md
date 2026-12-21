# Focal v2 — Event photo distribution

Focal matches people in group photos to their event selfies and delivers personal galleries through a Vercel web client.

## Architecture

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

The API validates one face per selfie. The worker aligns faces and extracts normalized features. NumPy combines each member’s best selfie (65%) and centroid (35%), rejects ambiguous winners, and assigns at most one face per member per photo. Clothing has no influence. Each photo commit updates processing progress. Authorized clients can request 480 px WebP previews with `?thumb=1`.

See the [backend guide](backend/README.md) for model licenses, offline checks, thresholds, storage and legacy event migration.

## 🚀 Quick Start Guide

### Step 1: Start the Backend locally

1. Navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Create a virtual environment and activate it:
   ```bash
   python -m venv venv
   # On Windows:
   venv\Scripts\activate
   # On macOS/Linux:
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   python download_models.py
   python -m app.services.inference --check
   ```
4. Copy the environment template, set a stable `SECRET_KEY`, and remove stale model or threshold overrides:
   ```bash
   copy .env.example .env
   ```
5. Start the development server:
   ```bash
   python run.py
   ```
   The backend runs on **`http://localhost:7860`**. Visit interactive API docs at `http://localhost:7860/docs`.

---

### Step 2: Start the Web Client

1. Open a new terminal and navigate to the web directory:
   ```bash
   cd web
   ```
2. Install Node dependencies:
   ```bash
   npm install
   ```
3. Copy the environment template:
   ```bash
   copy .env.example .env
   ```
4. Launch the development server:
   ```bash
   npm run dev
   ```
   Open **`http://localhost:5173`** in your browser.

---

### Alternative: Local Docker Compose

You can boot the entire stack (backend + frontend) in a single command using Docker Compose:
```bash
export SECRET_KEY="$(openssl rand -hex 32)"  # Generate once and keep stable across restarts
docker compose up --build
```
- Web Client: `http://localhost:5173`
- Backend API: `http://localhost:7860`

---

## ⚙️ Environment Variables

### Backend Configuration (`backend/.env`)

| Variable | Description | Default |
| :--- | :--- | :--- |
| `SECRET_KEY` | JWT signing secret key. Must be a secure random string in production. | *None (Fails fast in production)* |
| `DEBUG` | Enables development fallback secret keys and logs warning. | `false` |
| `PORT` | Port the FastAPI application listens on. | `7860` |
| `DATABASE_URL` | SQLite async connection URL. | `sqlite+aiosqlite:///./focal.db` |
| `CORS_ORIGINS` | Additional allowed origins, comma-separated. Local development origins are built in. | Empty |
| `RECOGNITION_MODEL` | SFace float32 embeddings | `SFace` |
| `DETECTOR_BACKEND` | OpenCV face detector | `yunet` |
| `SIMILARITY_THRESHOLD` | Face acceptance threshold | `0.40` |
| `FALLBACK_THRESHOLD` | Lower bound with two supporting selfies | `0.35` |
| `MATCH_MARGIN` | Minimum lead over runner-up user | `0.04` |

### Web Client Configuration (`web/.env`)

| Variable | Description | Example |
| :--- | :--- | :--- |
| `VITE_API_URL` | Base URL of the running FastAPI backend. | `http://localhost:7860` |

---

## ☁️ Production Deployment


### 1. Backend — Hugging Face Spaces (Docker SDK)

1. Create a new **Hugging Face Space** at [huggingface.co/spaces](https://huggingface.co/new-space).
2. Choose **Docker** as the SDK and use the **Blank** template.
3. In your Space's Settings, add your environment secrets:
   - `SECRET_KEY`: A secure random password (e.g. `openssl rand -hex 32`).
   - `DATABASE_URL` points to Supabase Postgres. Set `CORS_ORIGINS` to the Vercel web origin.
4. Deploy the contents of `backend/` at the Space root. Use persistent storage for `UPLOAD_DIR` writable by UID 10001. The image listens on port 7860.

### 2. Frontend — Vercel

1. Create a new project in **Vercel** pointing to your repository.
2. Configure build settings:
   - Framework Preset: **Vite**
   - Root Directory: `web`
3. Add Environment Variable:
   - `VITE_API_URL`: Point to your Hugging Face Space App URL (e.g. `https://your-username-your-space.hf.space`).
4. Click **Deploy**. Vercel will build the SPA and handle client routing redirects using `vercel.json` automatically.

---

## Reliability and access

The API checks membership and photo visibility for originals and previews. One supervised OpenCV process keeps both models warm. Event and gallery queries load only the relationships needed for their responses. Supabase stores metadata and embeddings. Keep uploaded files on persistent storage across Space restarts.
