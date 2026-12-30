# Architecture

Three independent services. Each has its own environment, dependencies, settings and tests.

```
Browser ── REST ──> backend (8000) ── REST ──> ai-engine (8001)
   ^                   │                          ^
frontend (3000)        └── PostgreSQL             └── model file, written by offline training
```

## Rules

1. The frontend talks only to the backend. It never calls the AI service or a data provider.
2. Only the backend uses PostgreSQL.
3. The AI service is stateless: observations go in, probabilities and explanations come out.
4. Feature code lives once, in `ai-engine/solar_ai/features`, and is used for both training and prediction. The backend sends raw observations, never computed features.
5. Without a 24-hour forecast model the AI service reports "not ready". It never returns an invented forecast.
6. Inside the backend, dependencies point inwards: `api → services → domain`. `domain` imports no framework.

## Modules

| Path | Responsibility | State |
|---|---|---|
| `frontend/src/app` | Routes: `/` simulator (`/?day=2024-05-10` for a day), `/live` current conditions, `/observations` NASA data, `/status` service status | Working |
| `frontend/src/features/solar-simulator/scene` | 3D scene: one file each for Sun, corona, regions, flare, CME, Earth, magnetosphere, solar wind, camera | Working |
| `frontend/src/features/live` | Live page: 24-hour charts, Kp, regions, alerts, update times | Working |
| `frontend/src/features/observations` | NASA data page: events, images, sources | Working |
| `frontend/src/features/solar-simulator/ui` | Object panel, AI result, timeline, controls | Working |
| `frontend/src/features/solar-simulator/state` | User choices (store) and animation time (clock, outside React) | Working |
| `frontend/src/lib/api-client.ts` | The only code that calls the backend | Working |
| `backend/app/api` | Routing, validation, error format | Regions, flares, model, predictions, health |
| `backend/app/services` | Scoring one region with the AI service | Working |
| `backend/app/domain` | Data quality and age rules | Working |
| `backend/app/infrastructure` | AI client, historical snapshot; later PostgreSQL and live feeds | Working without a database |
| `backend/app/integrations/nasa` | DONKI, Helioviewer and JSOC, each independent; storage and freshness | DONKI and Helioviewer working, JSOC pending |
| `backend/app/integrations/noaa` | Parsers and settings of the NOAA files | Tested with transcribed real records |
| `backend/app/services/live_data_manager.py`, `data_scheduler.py` | Live data: cache, freshness, retries, polling | Working |
| `backend/app/infrastructure/tables.py`, `backend/migrations` | Database tables and their migrations | Working |
| `backend/app/core` | Settings | Working |
| `ai-engine/data` | Download, verify and validate historical data | Working |
| `ai-engine/preprocessing` | Clean observations and build 24-hour labels | Working |
| `ai-engine/solar_ai/features` | Feature selection and gap filling | Working |
| `ai-engine/solar_ai/training` | Splits, fitting, calibration, export | Working |
| `ai-engine/solar_ai/evaluation` | Skill scores against a no-skill baseline | Working |
| `ai-engine/solar_ai/explainability` | SHAP values for one result | Working |
| `ai-engine/solar_ai/inference` | Load and check the model, predict | Working |
| `ai-engine/solar_ai/serving` | HTTP service: health, model info, predictions | Working |

## Where packages belong

SunPy, Astropy, XGBoost, scikit-learn and SHAP are only in `ai-engine`. SQLAlchemy is only in `backend`. FastAPI is in both because they are separate processes.

`ai-engine` has three layers, each including the previous one: `requirements.txt` (serve), `requirements-train.txt` (collect, preprocess, train), `requirements-dev.txt` (test).

## How a result reaches the screen

1. `ai-engine/scripts/export_snapshot.py` joins the cleaned observations with checked positions and recorded flares into `backend/data/snapshot.json`.
2. The simulator loads regions and flares from the backend.
3. Selecting a region calls `GET /api/v1/active-regions/{number}/prediction`. The backend sends that region's measurements to the AI service and passes its answer on unchanged.
4. If measurements are missing the answer is 409, and if the AI service is offline it is 503. The screen then shows the reason and no number.

## Observed and illustrative

In the scene and in the panels, a **solid** line marks something observed and a **dashed** line something illustrative. The flare and CME animations start only from a button. No code connects them to an AI result.
