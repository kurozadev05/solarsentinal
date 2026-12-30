# Data collection and preprocessing report

As of 21 December 2026. Machine-readable versions: `ai-engine/data/metadata/` and `ai-engine/data/processed/`.

## Collected

| Dataset | State | Records |
|---|---|---|
| SHARP/HED prepared data (CC0) | **Collected**, checksums verified | 2 tables, 11,440 rows each |
| GOES XRS Flare Report (unrestricted use) | **Not collected**: host blocked in the build environment | about 12 MB CSV, 1995 to 13 Dec 2026 |
| SWAN-SF, SHARP time series | **Not collected**: host blocked in the build environment | 4,098 region series, according to its paper |

The two missing datasets were researched from their official documentation. The GOES column names come from NCEI's own files. No SWAN-SF file has been opened, so no schema is claimed for it.

## Findings in the real HED/SHARP data

| Check | Result |
|---|---|
| Missing values, invalid times, unexpected columns, corrupted files | None |
| Exact duplicate rows | 410 in HED (102 regions), 259 in SHARP (88 regions). They pad regions to 40 rows |
| Same region and time with different values | None |
| Regions | 286 in each table, but only 276 in common. The README says they are identical |
| Sampling times | 9,687 (region, time) pairs match; other rows are often offset by 12 or 24 minutes |
| Units | SHARP values fit the documented units. The HED units are not documented in the paper or README |
| Physical check | In 2 rows the HED part holds more free energy than the whole region (up to 4% more) |
| Time standard | Not documented. The 12-minute grid matches SHARP's TAI times |

**The main limitation:** every region was selected because it flared, and only its last 24 hours are included. There are no quiet periods. Expect the C-class target to have almost no negatives. Any score from this dataset says "which class of flare", not "will it flare".

The repository's `SHARP_CV` and `HED_CV` folders were not collected: they were normalized before being split, so test data leaks into training.

## Preprocessing so far

| Step | HED | SHARP |
|---|---|---|
| Input | 11,440 | 11,440 |
| Exact duplicates removed | 410 | 259 |
| Other discards | 0 | 0 |
| Kept | 11,030 | 11,181 |

Merged: **12,524 observations in 296 regions**. Where one table has no row, its values stay empty.

`labelled_dataset.csv` does not exist yet: the pipeline stops until the GOES catalogue is present and verified.

## How labels are built

- **Prediction time** = observation time (UTC) + 12 minutes. HMI averages about 18 minutes of images centred on each timestamp, so this keeps later light out of the features.
- **Horizon:** 24 hours. A target is 1 if a flare of that class or stronger **starts** after the prediction time and no later than 24 hours after it, in the same region.
- **Targets:** `target_c_24h`, `target_m_24h`, `target_x_24h`. An X flare sets all three.
- **Overlapping flares** stay separate, each judged by its own start. A flare already in progress is not a future flare; `flare_in_progress` marks it.
- **Flares without a region:** if one is strong enough to change a 0, the target is left empty instead of being called negative.
- **Outside the catalogue's coverage:** the sample is discarded and counted.
- **Classes** come from NOAA's corrected irradiances. Older lists read GOES-8 to 15 classes about 30% lower, so some old C flares are M here.
- The authors' own flare class stays in `cleaned_observations.csv` but not in the labelled file, because it reveals the future.
- Before labelling, at least half of the regions must show the flare they were selected for. Otherwise region numbers or times do not line up, and the run stops.

## Sources

- HED/SHARP: doi:10.5281/zenodo.13734431, arXiv:2410.18562. The Zenodo page could not be read, so the copy in the authors' GitHub repository was used.
- GOES: Machol et al. (2026), doi:10.1029/2026JA035181, and NCEI's GOES Flare Report ReadMe
- SWAN-SF: Angryk et al. (2020), doi:10.1038/s41597-020-0548-x, data doi:10.7910/DVN/EBCFKM
- SHARP parameters: Bobra et al. (2014), doi:10.1007/s11207-014-0529-3
- HMI averaging: Couvidat et al. (2016), arXiv:1606.02368
