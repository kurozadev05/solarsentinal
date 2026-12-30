"use client";

import { useCallback } from "react";

import { type ActiveRegion, getModel, getPrediction, type ModelInfo, type RegionPrediction } from "@/lib/api-client";
import { useRequest } from "@/lib/use-request";

import { FEATURE_NAMES, formatAge, formatDateTime, formatPercent } from "../lib/format";
import { Facts } from "@/components/evidence";
import styles from "./panel.module.css";

/** The AI service's answer for one region, or the reason why there is none. */
export function PredictionPanel({ region }: { region: ActiveRegion }) {
  const quality = region.data_quality;
  return (
    <section aria-labelledby="prediction-title">
      <h3 id="prediction-title">AI model result</h3>
      {quality.status === "complete" ? (
        <LoadedPrediction region={region.active_region} />
      ) : (
        <div className={styles.unavailable}>
          <strong>No result for this region</strong>
          <p>
            {quality.missing_inputs.length
              ? `The model needs 16 measurements. Missing: ${quality.missing_inputs.map((n) => FEATURE_NAMES[n] ?? n).join(", ")}.`
              : "There are no magnetic measurements for this region here, and the model does not guess them. Flare records, sunspot reports and solar wind values cannot replace them."}
          </p>
        </div>
      )}
    </section>
  );
}

function LoadedPrediction({ region }: { region: number }) {
  const load = useCallback(
    (signal: AbortSignal) => Promise.all([getPrediction(region, signal), getModel(signal)]),
    [region],
  );
  const { state, retry } = useRequest(load);
  if (state.status === "loading") return <p role="status">Asking the AI service…</p>;
  if (state.status === "failed") {
    return (
      <div className={styles.unavailable} role="alert">
        <strong>AI result unavailable</strong>
        <p>{state.error.message} No number is shown, because there is no real one.</p>
        <button type="button" onClick={retry}>
          Try again
        </button>
      </div>
    );
  }
  return <Result answer={state.data[0]} model={state.data[1]} />;
}

function Result({ answer, model }: { answer: RegionPrediction; model: ModelInfo }) {
  const { prediction, explanation, data_quality: quality } = answer;
  const probability = prediction.positive_class_probability;
  const scores = model.evaluation?.test;
  const interval = model.evaluation?.test_95_percent_interval_by_region?.roc_auc;
  const unusual = prediction.input_validation.outside_training_range;
  return (
    <>
      <p className={styles.question}>{prediction.target_description}</p>
      <div className={styles.probability}>
        <output>{formatPercent(probability)}</output>
        <span>
          Probability: {prediction.positive_class_label}
          <br />
          Model&rsquo;s answer: {prediction.predicted_class ? "yes" : "no"}
        </span>
      </div>
      <div className={styles.gauge} aria-hidden="true">
        <i style={{ width: `${probability * 100}%` }} />
        <b style={{ left: `${prediction.decision_threshold * 100}%` }} />
      </div>
      <p className={styles.small}>
        The mark at {formatPercent(prediction.decision_threshold)} is the limit for a yes.
      </p>

      {quality.stale && (
        <p className={styles.warning} role="note">
          <strong>Old data.</strong> These measurements are {formatAge(quality.age_days ?? 0)}. This is a
          replay of a past day, not a forecast for today.
        </p>
      )}

      <Facts
        items={[
          ["Measured", formatDateTime(answer.observed_at)],
          ["Input data", "Historical, 16 of 16 values present"],
          ["Range check", unusual.length
            ? `Outside training range: ${unusual.map((n) => FEATURE_NAMES[n] ?? n).join(", ")}`
            : "All values within the training range"],
          ["Seen in training", answer.in_unseen_test_period ? "No, from the test period" : "Yes, so this result is not a test"],
        ]}
      />

      <h4>What pushed the result</h4>
      {explanation ? <Contributions items={explanation.contributions} /> : <p>No explanation is available for this result.</p>}

      <h4>What it means</h4>
      <ul className={styles.notes}>
        {model.is_24_hour_forecast ? (
          <li>Of many regions given this probability, about that share should flare in this way within 24 hours.</li>
        ) : (
          <>
            <li>
              Among regions that are about to flare and get a similar score, roughly {formatPercent(probability)} should
              produce an M- or X-class flare and the rest a C-class flare.
            </li>
            <li>It is not the chance that a flare happens. The model was only shown regions that did flare.</li>
          </>
        )}
        <li>It cannot give the time or exact strength of a flare, or say anything about a CME.</li>
        <li>The flare and CME animations are not connected to this result.</li>
      </ul>

      <h4>How good the model is</h4>
      {scores ? (
        <>
          <Facts
            items={[
              ["Strong flares caught", formatPercent(scores.recall)],
              ["Strong-flare calls that were right", formatPercent(scores.precision)],
              ["ROC-AUC (0.5 is chance)", scores.roc_auc === null ? "not available"
                : `${scores.roc_auc.toFixed(2)}${interval ? `, likely ${interval[0].toFixed(2)} to ${interval[1].toFixed(2)}` : ""}`],
            ]}
          />
          <p className={styles.small}>
            Measured on {model.training.test.regions} later regions the model had never seen,{" "}
            {model.training.test.from.slice(0, 4)} to {model.training.test.to.slice(0, 4)}.
          </p>
        </>
      ) : (
        <p>No test scores were saved with this model.</p>
      )}
      <Facts items={[["Model", model.algorithm.replaceAll("_", " ")], ["Version", <code key="v">{prediction.model_version}</code>]]} />
    </>
  );
}

function Contributions({ items }: { items: { feature: string; contribution: number }[] }) {
  const top = items.slice(0, 5);
  const largest = Math.max(...top.map((item) => Math.abs(item.contribution)));
  return (
    <>
      <ul className={styles.contributions}>
        {top.map(({ feature, contribution }) => (
          <li key={feature}>
            <span>{FEATURE_NAMES[feature] ?? feature}</span>
            <span className={styles.bar} aria-hidden="true">
              <i data-raises={contribution > 0} style={{ width: `${(Math.abs(contribution) / largest) * 50}%` }} />
            </span>
            <span>{contribution > 0 ? "raised" : "lowered"}</span>
          </li>
        ))}
      </ul>
      <p className={styles.small}>
        The five strongest of 16 inputs (SHAP values). They show how this model decided, not what causes flares.
      </p>
    </>
  );
}
