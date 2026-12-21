"use client";

import type { ActiveRegion } from "@/lib/api-client";

import { DISTANCE_COMPRESSION } from "../lib/geometry";
import { registerLabel, regionLabel } from "../lib/labels";
import { selectedRegion, useSimulator } from "../state/store";
import styles from "./scene-labels.module.css";

export function SceneLabels({ regions }: { regions: ActiveRegion[] }) {
  const selected = useSimulator((state) => selectedRegion(state.selection));
  const earthImageFailed = useSimulator((state) => state.earthImageFailed);
  const select = useSimulator((state) => state.select);
  return (
    <div className={styles.layer}>
      {regions.map(({ active_region: region }) => (
        <button
          key={region}
          ref={registerLabel(regionLabel(region))}
          type="button"
          className={styles.region}
          aria-pressed={selected === region}
          aria-label={`Active region ${region}`}
          onClick={() => select({ kind: "region", region })}
        >
          {region}
        </button>
      ))}
      <span ref={registerLabel("earth")}>
        Earth{earthImageFailed && " (image could not be loaded)"}
      </span>
      <span ref={registerLabel("scale")}>1 au, drawn {DISTANCE_COMPRESSION} times shorter</span>
    </div>
  );
}
