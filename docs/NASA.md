# NASA data

## Providers

| Provider | Supplies | State |
|---|---|---|
| [DONKI](https://ccmc.gsfc.nasa.gov/tools/DONKI/) (NASA/CCMC) | Flares, CMEs, CME analyses, geomagnetic storms, particle events, shocks, notifications | Built and tested with real answers |
| [Helioviewer](https://api.helioviewer.org/docs/v2/api/index.html) | Images from SDO (AIA, HMI) and SOHO (LASCO) | Built and tested with a real answer |
| [JSOC](http://jsoc.stanford.edu/) SHARP | Magnetic measurements of active regions | **Pending**: no request has succeeded yet |

The code was developed where these servers are blocked. The real answers were read with a web reader and became test data. Run `python -m app.integrations.nasa.check` in `backend/` to confirm each live connection.

**No API key is needed.** On 30 September 2026 DONKI moved from `api.nasa.gov` and `kauai.ccmc.gsfc.nasa.gov` to `https://ccmc.gsfc.nasa.gov/DONKI-API/get`. The old addresses lead to a web page. The client treats a redirect or a web page as an error, so another move will be noticed.

## Behaviour

- **Fetching:** only when somebody asks, and only if the stored copy is too old: 5 minutes for the last 14 days, 30 days for older ones.
- **Failures:** up to 3 attempts with growing waits, then a 60 second pause. Stored data is shown and marked as old. Data is never replaced by examples.
- **Duplicates:** the provider's own event ID is unique in the database. Revised events are updated. DONKI gives CME analyses no ID, so theirs is made from the CME, the page number and the measured feature.
- **Provenance:** each event keeps its source, ID, link, original record, time of retrieval, and a list of values that were missing.

## Tables (migration 0001)

`space_weather_events`, `solar_images`, `region_observations`, `sync_runs`. Image files are cached in `backend/cache/images`.

## Can live data feed the AI model?

**Not the current one.** It needs 16 inputs:

| Inputs | Live source |
|---|---|
| 10 SHARP values, such as magnetic flux and current helicity | JSOC near-real-time SHARP series |
| 6 HED values (energy, shear, current, helicity, gradient and twist of a region's core) | None. A research team computed them from the magnetic field maps |

DONKI events and images are not measurements of these quantities and are never sent to the model.

**What a live-capable model would cost.** As an experiment, the same random forest was trained with the 10 SHARP inputs only, on the same data and split:

| Test set | 16 inputs | 10 SHARP inputs |
|---|---|---|
| ROC-AUC | 0.79 (0.69 to 0.86) | 0.72 (0.61 to 0.81) |
| PR-AUC | 0.63 | 0.46 |
| Precision / recall | 0.53 / 0.75 | 0.46 / 0.79 |

JSOC data is free. SHARP values come every 12 minutes, near-real-time ones ordinarily within three hours and with preliminary calibration. `jsoc_info` is asked for table values only, so no image export is ordered.

The experimental model was not saved or connected. Before that, JSOC must be verified, near-real-time values must be compared with the archive values used in training, and the question itself must change: this training data still has no quiet regions.

## Visualization

- **Real image on the sphere:** every point shows the image pixel in front of it as seen from Earth, corrected for the tilt of the solar axis. This is a projection, not a reconstruction. The far side is striped, because it was not visible. Drawn loops and the corona are hidden in this mode.
- **Regions on other days** are known only through their flares, so each stands where NASA located the nearest flare.
- **CMEs drawn from reported values** use NASA's direction and half width, which are themselves a cone fitted by analysts. The straight path, shape and brightness are simplified.
