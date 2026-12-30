"use client";

import { Facts } from "@/components/evidence";
import { formatDateTime } from "@/lib/format";
import { getLiveRegions, getProviders } from "@/lib/nasa-api";
import { useRequest } from "@/lib/use-request";

import styles from "./observations.module.css";

const STATUS = {
  ok: "Working",
  failing: "Not answering",
  never_requested: "Not asked yet",
  pending: "Pending, never verified",
} as const;

export function SourceMonitor({ revision }: { revision: number }) {
  return <Sources key={revision} />;
}

function Sources() {
  const { state } = useRequest(getProviders);
  return (
    <section>
      <h2>Data sources</h2>
      {state.status === "loading" && <p role="status">Checking…</p>}
      {state.status === "failed" && <p role="alert">{state.error.message}</p>}
      {state.status === "ready" && (
        <table className={styles.sources}>
          <thead>
            <tr>
              <th>Source</th>
              <th>Status</th>
              <th>Last success</th>
            </tr>
          </thead>
          <tbody>
            {state.data.providers.map((p) => (
              <tr key={p.name}>
                <td>
                  <a href={p.source.url} target="_blank" rel="noreferrer">
                    {p.name}
                  </a>
                  <small>{p.supplies}</small>
                </td>
                <td data-status={p.status}>
                  {STATUS[p.status]}
                  {p.error && <small>{p.error}</small>}
                </td>
                <td>{p.last_success_at ? formatDateTime(p.last_success_at) : "never"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

export function RegionMonitor() {
  const { state } = useRequest(getLiveRegions);
  return (
    <section>
      <h2>Active regions now, and the AI model</h2>
      {state.status === "loading" && <p role="status">Asking for current measurements…</p>}
      {state.status === "failed" && <p role="alert">{state.error.message}</p>}
      {state.status === "ready" && (
        <>
          {state.data.integration === "pending" ? (
            <p>
              No current SHARP measurements: {state.data.problem}. This source is still being connected.
            </p>
          ) : state.data.items.length === 0 ? (
            <p>SHARP lists no magnetic patches right now.</p>
          ) : (
            <Facts
              items={state.data.items.map((r) => [
                r.active_regions.length ? r.active_regions.join(", ") : `Patch ${r.patch_number}`,
                `measured ${formatDateTime(r.observed_at)}`,
              ])}
            />
          )}
          <p className={styles.notice}>
            <strong>No live AI result.</strong>{" "}
            {state.data.model_compatibility?.compatible
              ? "The inputs would fit, but live scoring is not switched on."
              : (state.data.model_compatibility?.explanation ??
                "The AI service is offline, so its inputs cannot be compared.")}
          </p>
        </>
      )}
    </section>
  );
}
