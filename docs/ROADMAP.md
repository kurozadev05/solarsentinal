# Roadmap

Each phase ends with something that runs and a check that proves it.

| Phase | Work | Done when |
|---|---|---|
| 0. Foundation | Services, environments, conventions | **Done** |
| 1. Historical data | Collection, validation, labels | Code **done**. Open: collect GOES and SWAN-SF, add a SWAN-SF reader, produce the first real `labelled_dataset.csv` |
| 2. Model (started: baseline on a narrower question) | 24-hour target, persistence baseline, XGBoost, SHAP | The model beats climatology and persistence on unseen later years, with uncertainty stated |
| 3. Monitoring (started: NASA events and images, live NOAA data) | Verify JSOC, store the history of live X-ray flux | Seven days of live X-ray flux with gaps shown as gaps |
| 4. Forecast service | AI endpoint, stored forecasts, explanations | A forecast can be reproduced from its stored inputs and model version |
| 5. Interface (started: simulator for any day, real images, NASA data page, live charts) | Search across years | Usable by keyboard and on a phone |
| 6. Operation | CI, containers, monitoring, drift checks | Live forecasts are scored automatically against what happened |

## Decisions to respect in phase 2

- **Split by region and by time, never by row.** Neighbouring rows of one region are nearly identical, so a random split reports skill that does not exist.
- **Fit scaling on training folds only.**
- **Accuracy is not a metric here.** Strong flares are rare, so "never" scores high. Use the True Skill Statistic, Brier skill score and a reliability diagram.
- **Train and serve on the same kind of data.** Live SHARP data is near-real-time; the archive is definitive. Region patch numbers differ between the two, so join on NOAA numbers and time.

## Main risks

| Risk | Response |
|---|---|
| HED/SHARP data has no quiet regions | Use it for method development only; train on SWAN-SF |
| X-class flares are very rare | Report X results with wide uncertainty, or not at all |
| Provider formats change | Schema validation stops the pipeline instead of guessing |
