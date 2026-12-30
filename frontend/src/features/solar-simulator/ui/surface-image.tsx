"use client";

import { useCallback, useEffect } from "react";

import { formatDateTime } from "@/lib/format";
import { getClosestImage } from "@/lib/nasa-api";
import { useRequest } from "@/lib/use-request";

import { useSimulator } from "../state/store";
import styles from "./surface-image.module.css";

/** Loads the chosen real image for the scene and states what it is. */
export function SurfaceImage({ instrument, time }: { instrument: string; time: string }) {
  const load = useCallback((signal: AbortSignal) => getClosestImage(instrument, time, signal), [instrument, time]);
  const { state } = useRequest(load);
  const failed = useSimulator((s) => s.surfaceImageFailed);
  const image = state.status === "ready" ? state.data : null;

  useEffect(() => {
    useSimulator.setState({ surfaceImage: image, surfaceImageFailed: false });
    return () => useSimulator.setState({ surfaceImage: null });
  }, [image]);

  if (state.status === "loading") return <p className={styles.caption}>Looking for a real image…</p>;
  if (!image || failed) {
    return (
      <p className={styles.caption} data-problem role="alert">
        No real image, so the Sun is drawn.{" "}
        {state.status === "failed" ? state.error.message : "The image file could not be loaded."}
      </p>
    );
  }
  return (
    <p className={styles.caption}>
      <strong>
        {image.observatory} {image.instrument} {image.wavelength}, {formatDateTime(image.observed_at)}
      </strong>
      Real flat image placed on a sphere. It shows no true depth. The striped side was not visible from Earth.
      Source: {image.source.title}, NASA.
    </p>
  );
}
