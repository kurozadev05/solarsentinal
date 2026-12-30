import type { ReactNode } from "react";

import type { Source } from "@/lib/api-client";

import styles from "./evidence.module.css";

/** Solid mark: observed. Dashed mark: illustrative. The same rule holds in the 3D scene. */
export function Evidence({ kind, children }: { kind: "observed" | "illustrative"; children: ReactNode }) {
  return (
    <p className={styles.evidence} data-kind={kind}>
      <strong>{kind === "observed" ? "Observed" : "Illustrative"}</strong> {children}
    </p>
  );
}

export function SourceLink({ source }: { source: Source }) {
  return (
    <a href={source.url} target="_blank" rel="noreferrer">
      {source.title}
    </a>
  );
}

export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className={styles.facts}>
      {items.map(([term, value]) => (
        <div key={term}>
          <dt>{term}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
