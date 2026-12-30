# API conventions

| Topic | Rule |
|---|---|
| Base path | Public API under `/api/v1`. Health checks are unversioned |
| Names | Plural nouns, kebab-case paths, `snake_case` fields and parameters |
| Time | ISO 8601 UTC with `Z`. SHARP times are TAI and are converted before they reach the API |
| Units | In the field name: `xray_flux_w_m2`, `area_microhemispheres` |
| Ranges | `start` inclusive, `end` exclusive |
| Lists | `{"items": [...], "next_cursor": "..." or null}`, with `limit` (default 100, maximum 1000) |
| Missing data | `null`, never `0` or a sentinel number |
| Errors | `application/problem+json` (RFC 9457): `title`, `status`, `detail`, and `errors` for a 422 |
| Breaking change | New version: `/api/v2` |

The AI service is internal and returns errors as `{"detail": ...}`; rejected input also lists each field. The backend turns its failures into 502 or 503.

A forecast must always state its model version, issue time, validity window, flare threshold and probability.

## Available now

| Service | Endpoint | Meaning |
|---|---|---|
| backend | `GET /api/v1/active-regions` | Regions of the snapshot: position, last measurements, data quality |
| backend | `GET /api/v1/active-regions/{number}/prediction` | The AI service's answer, unchanged. 409 without inputs, 502/503 if the AI fails |
| backend | `GET /api/v1/flares` | Recorded flares around the snapshot |
| backend | `GET /api/v1/model` | Model description and test scores |
| both | `GET /health/live` | Process is running |
| backend | `GET /health/ready` | 200 `ok`; 200 `degraded` (AI missing); 503 `unavailable` (database missing) |
| AI | `GET /health/ready` | 503 `no_model` or `model_is_not_a_forecast` until a 24-hour forecast model exists |

### NASA data (`/api/nasa`)

Observed data only. Days are UTC, and `start_date` and `end_date` are both included (default: the last 7 days, at most 120).

| Endpoint | Filters |
|---|---|
| `GET /flares` | `min_class`, `active_region` |
| `GET /cmes` | `min_speed_km_s` |
| `GET /cme-analysis` | `cme_id`, `most_accurate_only` |
| `GET /geomagnetic-storms` | `min_kp` |
| `GET /solar-particles` | |
| `GET /interplanetary-shocks` | `location` |
| `GET /notifications` | `message_type` |
| `GET /solar-images/closest` | `instrument`, `time`. 404 if no image lies within 3 hours |
| `GET /solar-images`, `/solar-images/instruments`, `/solar-images/{id}/file` | Stored images, instruments, the JPEG |
| `GET /active-regions` | Current SHARP data (pending) and what the model lacks |
| `GET /status`, `/sync-status` | Providers; last success and failure of each dataset |

`sync.status` is `fresh`, or `stale` when a provider failed and stored data is shown. With nothing stored, a failure is 502, never an empty list.

### Live conditions (`/api/live`)

`GET /xray`, `/solar-wind`, `/solar-wind/magnetic-field`, `/kp-index`, `/alerts`, `/solar-regions`, `/radio-flux`, `/flare-probabilities`, `/status`, `/ai-prediction`. Each dataset has `status` (`fresh` or `stale`), `observed_at`, `retrieved_at`, `checked_at`, `next_update_at`, `last_error`, `units`, `source` and `items`, oldest first. No data at all is 503. Details: [LIVE.md](LIVE.md).

### AI service (port 8001)

| Endpoint | Returns |
|---|---|
| `GET /health` | Service status, whether a model is loaded, its version, and the problem if not |
| `GET /model-info` | Algorithm, target, training data, features, test scores |
| `POST /predict` | Class, probability, target, model version, input validation |
| `POST /explain` | SHAP contribution of each input. 501 if the model is not a random forest |

`POST /predict` takes one JSON object with exactly the 16 features. The interactive docs at `/docs` give units and accepted ranges.

- **Rejected with 422, naming each field:** missing, extra, `null`, text, or a physically implausible value.
- **Accepted with a warning:** a plausible value outside the range seen in training.
- **503:** no valid model is loaded. There is no substitute answer.

Examples in `ai-engine/examples/` are real test-set observations: `predict_request.json` (region correctly called M/X) and `predict_request_missed.json` (an M-class flare the baseline missed).

## Planned

| Endpoint | Phase |
|---|---|
| `GET /api/v1/xray-flux?start&end` | 3 |
| Filters for flares and regions (`start`, `end`, `min_class`) | 3 |
| `GET /api/v1/forecasts/latest` | 4 |
| `GET /api/v1/forecasts/{id}/explanation` | 4 |
| AI: forecasts from live observations | 4 |
