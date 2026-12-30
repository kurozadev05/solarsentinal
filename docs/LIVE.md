# Live monitoring

Current conditions from NOAA's Space Weather Prediction Center (SWPC). Free, public, no key, no registration. The page is http://localhost:3000/live. NASA's events and images are described in [NASA.md](NASA.md).

**Monitoring is not forecasting.** Nothing here is sent to the AI model, and no AI forecast is shown for the present.

## Files in use

All under `https://services.swpc.noaa.gov`.

| Endpoint of ours | NOAA file | Asked every | Called stale after |
|---|---|---|---|
| `/api/live/xray` | `/json/goes/primary/xrays-1-day.json` | 60 s | 15 min |
| `/api/live/solar-wind` | `/json/rtsw/rtsw_wind_1m.json` | 60 s | 20 min |
| `/api/live/solar-wind/magnetic-field` | `/json/rtsw/rtsw_mag_1m.json` | 60 s | 20 min |
| `/api/live/kp-index` | `/products/noaa-planetary-k-index-forecast.json` | 5 min | 7 h |
| `/api/live/alerts` | `/products/alerts.json` | 2 min | 10 min without contact |
| `/api/live/solar-regions` | `/json/solar_regions.json` | 30 min | 48 h |
| `/api/live/radio-flux` | `/json/f107_cm_flux.json` | 30 min | 36 h |
| `/api/live/flare-probabilities` | `/json/solar_probabilities.json` | 60 min | 72 h |

Stale is judged by the time of the newest measurement, not by when we asked.

`GET /api/live/status` gives, for each: last success, next update, freshness, last error. `GET /api/live/ai-prediction` says why there is no live AI result.

Flares, CMEs, images and their sync status already exist and are not repeated: `/api/nasa/flares`, `/api/nasa/cmes`, `/api/nasa/solar-images/closest`, `/api/nasa/sync-status`.

## How it works

1. The first request for a dataset fetches it. `data_scheduler` then refreshes it in the rhythm above for as long as somebody looks at it, and stops 10 minutes after the last look (`LIVE_IDLE_MINUTES`).
2. Unchanged files are not sent again: requests carry the file's ETag or change date.
3. Each attempt tries up to 3 times. After a failure the pause doubles each time, up to 15 minutes. The last real data stays on screen with the error and, once old, marked stale. With no data at all the answer is 503.
4. The last good copy is kept in the table `live_datasets` (migration 0002), so it survives a restart. History is not collected: each file replaces the one before.

Run one backend process. Several would each poll NOAA on their own.

## Facts about the data

- **Several spacecraft share the solar wind files.** Only rows that NOAA marks `active` are used. In December 2026 this was SOLAR1, with ACE and IMAP inactive.
- **Rows with a quality flag, null or -9999** become "no value". Gaps are drawn as gaps.
- **Region numbers** have four digits in the file: 4593 is region 14593. The longitude column counts east as positive, so the position is read from the text (S17W12).
- **Flare class** next to the X-ray flux is derived by us from the long band, by its definition. It is a flux level, not a flare detection.
- **Kp** rows marked `predicted`, and the flare probabilities, are NOAA's forecasts. They are labelled so.
- NOAA changed several formats in 2026 (Service Change Notice 26-21). A missing column is reported as "format has changed" instead of being guessed.

## In the simulator

On today's scene: region positions and reports from NOAA, wind, field and Kp in the Earth panel, NOAA messages and CMEs in the timeline. Particles move in proportion to the measured speed when it is fresh. Their paths and number, the drawn magnetic field and its size are illustrative and do not react to Bz or Kp.

## Why no live AI forecast

See [NASA.md](NASA.md#can-live-data-feed-the-ai-model). In short: 6 of 16 inputs have no live source, the model does not answer a forecast question, and near-real-time SHARP values differ in calibration from the archive values used in training.
