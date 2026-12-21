# Baseline model report

Trained 21 December 2026. All numbers come from `ai-engine/reports/evaluation_report.json`.

## This is not yet a 24-hour forecast

The intended target, M-class or stronger within 24 hours, needs `labelled_dataset.csv`. That file does not exist because the GOES catalogue has not been collected.

The model was trained on the only verified label available: the published class of the flare each region was selected for. It answers a narrower question:

> Given that this region is about to flare, is the flare M/X-class rather than C-class?

It has never seen a quiet region, so it cannot say whether a flare will happen. The AI service therefore still reports "not ready".

## Setup

| | Training | Test |
|---|---|---|
| Regions | 222 (77 M/X) | 74 (24 M, no X) |
| Observations | 9,436 | 3,088 |
| Period | Jul 2010 to Dec 2015 | Dec 2015 to Dec 2022 |

- **Inputs:** 16 magnetic measurements (6 HED, 10 SHARP). Region number, time, class and the "table present" flags are excluded.
- **Missing values:** the region's previous value if it is at most 37 minutes old, then the training median.
- **Imbalance:** class weights. No oversampling.
- **Probabilities:** calibrated on held-out training regions.
- **Threshold:** 0.359, the share of positives in training.

## Results on the test set

| Metric | Logistic regression | Random forest (selected) | 95% interval, random forest |
|---|---|---|---|
| Precision | 0.50 | **0.53** | 0.37 to 0.67 |
| Recall | 0.50 | **0.75** | 0.62 to 0.87 |
| F1 | 0.50 | **0.62** | 0.48 to 0.73 |
| ROC-AUC | 0.72 | **0.79** | 0.69 to 0.86 |
| PR-AUC (no skill: 0.32) | 0.60 | **0.63** | 0.42 to 0.78 |
| True Skill Statistic | 0.27 | **0.44** | 0.27 to 0.59 |
| Brier score (no skill: 0.218) | 0.183 | **0.170** | 0.136 to 0.209 |

Intervals resample whole regions, because rows of one region are almost copies. The real sample size is 74, not 3,088.

The two models tied in validation (PR-AUC 0.769 and 0.768). The forest was selected by that hair's breadth, so treat its test advantage as provisional.

## Errors

| Random forest | Observations | Regions, at the last observation |
|---|---|---|
| False positive: said M/X, was C | 663 | 21 of 50 |
| False negative: said C, was M/X | 241 | 3 of 24 |

A false negative is the costly error: a strong flare called weak. A false positive is an unnecessary alert. The threshold favours catching strong flares, so about half of the alerts are wrong.

## What the forest relies on

Shuffling `hed_energy`, the free magnetic energy of the active core, costs 0.16 PR-AUC. The next, `sharp_r_value`, costs 0.03. This shows what the model uses, not what causes flares. Many inputs are strongly correlated and share importance.

## Leakage checks

| Check | Result |
|---|---|
| Regions shared by training and test | None |
| Training data later than test data | None |
| Imputation, scaling, calibration and threshold | Training data only |
| Trained on shuffled region labels | No skill on average: ROC-AUC 0.51 over 12 runs (0.43 to 0.62), against 0.79 for the real labels |
| Reloaded model, and a second training run | Same results |

## Remaining limitations

- At least one published class is questionable: region 12887 is labelled M, but the flare that began 30 minutes after its last observation was X1.0 (28 October 2021, 15:17 UTC). Both count as "M or X" here, so the scores do not change.
- Every region was chosen because it flared. Scores will not carry over to daily forecasting.
- Published classes probably changed scale when GOES-16 became the primary satellite in December 2019, so the same label may mean slightly different strengths in training and in part of the test set.
- No X-class flare is in the test set, so nothing is known about X-class performance.
- The model predicts neither the time nor the exact size of a flare.

## Train again

From `ai-engine/`, with its environment active:

```bash
python -m solar_ai.training.train --target source_class_m_or_x   # reproduces this report
python -m solar_ai.training.train                                # 24-hour M-class, once labels exist
```
