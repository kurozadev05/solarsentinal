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
