# Solar Sentinel

Solar activity monitoring, historical analysis and flare forecasting.

**State:** the three services start and report their health. Historical data collection and preprocessing work. NASA events (DONKI) and solar images (Helioviewer) are connected. A live page shows X-rays, solar wind, magnetic field, Kp, alerts and active regions from NOAA. A baseline model answers a narrower question, and an interactive 3D simulator shows its real results for a historical day, 28 October 2021. There is no 24-hour forecast yet, because the GOES catalogue still has to be downloaded.

| Service | Folder | Port | Stack |
|---|---|---|---|
| Frontend | `frontend/` | 3000 | Next.js, React, TypeScript, React Three Fiber |
| Backend | `backend/` | 8000 | FastAPI, SQLAlchemy, PostgreSQL |
| AI | `ai-engine/` | 8001 | scikit-learn, XGBoost, SHAP, SunPy |

More: [architecture](docs/ARCHITECTURE.md) · [API conventions](docs/API.md) · [data report](docs/DATA.md) · [live monitoring](docs/LIVE.md) · [NASA data](docs/NASA.md) · [model report](docs/MODEL.md) · [roadmap](docs/ROADMAP.md)

## Requirements

Python 3.12 or newer (tested on 3.12 and 3.14), Node.js 22 and Docker (for PostgreSQL only).

## Run

Use one terminal per service. Each one also starts without the others.
On Windows, activate environments with `.venv\Scripts\activate` and use `copy` instead of `cp`.

**Database**

```bash
cp .env.example .env
docker compose up -d
```

Without Docker, skip this step and put `DATABASE_URL=sqlite:///./solar_sentinel.db` in `backend/.env`.

**Backend** (API docs at http://localhost:8000/docs)

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
alembic upgrade head                        # creates or updates the tables
python -m app.integrations.nasa.check       # asks every provider one real question
uvicorn app.main:app --reload --port 8000
```

**AI** (API docs at http://localhost:8001/docs)

```bash
cd ai-engine
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn solar_ai.serving.main:app --reload --port 8001
```

**Frontend** (http://localhost:3000)

```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev
```

The simulator needs the backend and the AI service, but not the database. The NASA data page and other days need the database. The live page (http://localhost:3000/live) needs the backend and an internet connection. http://localhost:3000/status shows each service. "AI: not ready" is correct until a 24-hour forecast model is trained; the simulator still gets results.

## Collect and prepare data

From `ai-engine/`, with its environment active:

```bash
python -m data.download_hed           # SHARP/HED tables, 2.5 MB
python -m data.download_goes          # NOAA flare catalogue, about 12 MB
python -m data.download_sharp         # lists SWAN-SF files; add --match TEXT or --all to download
python -m data.dataset_inspector      # validates everything collected
python -m preprocessing.pipeline      # writes data/processed/
```

Files in `data/raw/` are read-only and never overwritten. Every attempt is recorded in `data/metadata/download_log.json`. The pipeline exits with code 2, without a labelled dataset, if a column or label cannot be verified.

## Train

```bash
python -m solar_ai.training.train                                # M-class within 24 hours; needs the GOES catalogue
python -m solar_ai.training.train --target source_class_m_or_x   # works now; not a forecast, see the model report
```

The model goes to `artifacts/`, its evaluation to `reports/`.

## Ask the model

With the AI service running, from `ai-engine/`:

```bash
curl http://localhost:8001/health
curl http://localhost:8001/model-info
curl -X POST http://localhost:8001/predict -H "Content-Type: application/json" -d @examples/predict_request.json
```

It scores the values you send. No live solar data is connected. To serve only, `requirements.txt` is enough.

## Test

```bash
cd backend   && pytest && ruff check .
cd ai-engine && pytest && ruff check .
cd frontend  && npm run lint && npm run typecheck && npm run build
```
