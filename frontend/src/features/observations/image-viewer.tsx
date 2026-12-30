"use client";

import { useCallback, useState } from "react";

import { formatDateTime } from "@/lib/format";
import { getClosestImage, type Instrument, type SolarImage } from "@/lib/nasa-api";
import { useRequest } from "@/lib/use-request";

import styles from "./observations.module.css";

interface Props {
  instruments: Instrument[];
  instrument: string;
  onInstrument: (key: string) => void;
  /** The image nearest to this moment is shown. */
  time: string;
}

export function ImageViewer({ instruments, instrument, onInstrument, time }: Props) {
  const about = instruments.find((i) => i.key === instrument);
  return (
    <section aria-label="Solar image">
      <div className={styles.imageBar}>
        <label>
          Instrument
          <select value={instrument} onChange={(event) => onInstrument(event.target.value)}>
            {instruments.map((i) => (
              <option key={i.key} value={i.key}>
                {i.observatory} {i.instrument} {i.wavelength}
              </option>
            ))}
          </select>
        </label>
        <p>{about?.shows}</p>
      </div>
      <LoadedImage key={`${instrument}/${time}`} instrument={instrument} time={time} />
    </section>
  );
}

function LoadedImage({ instrument, time }: { instrument: string; time: string }) {
  const load = useCallback((signal: AbortSignal) => getClosestImage(instrument, time, signal), [instrument, time]);
  const { state, retry } = useRequest(load);
  if (state.status === "ready") return <Picture image={state.data} />;
  return (
    <div className={styles.frame} role="status">
      {state.status === "loading" ? (
        <p>Looking for the image nearest to {formatDateTime(time)}…</p>
      ) : (
        <div>
          <p>No image. {state.error.message}</p>
          <button type="button" onClick={retry}>
            Try again
          </button>
        </div>
      )}
    </div>
  );
}

function Picture({ image }: { image: SolarImage }) {
  const [failed, setFailed] = useState(false);
  return (
    <figure className={styles.figure}>
      {failed ? (
        <div className={styles.frame}>
          <p>The image is listed, but its file could not be loaded.</p>
        </div>
      ) : (
        // The backend already serves the right size, so the framework's optimizer is not needed.
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={image.file_url}
          alt={`${image.observatory} ${image.instrument} image of the Sun, ${formatDateTime(image.observed_at)}`}
          width={1024}
          height={1024}
          crossOrigin="anonymous"
          onError={() => setFailed(true)}
        />
      )}
      <figcaption>
        <strong>{formatDateTime(image.observed_at)}</strong> {image.observatory} {image.instrument},{" "}
        {image.wavelength}. Image:{" "}
        <a href={image.source.url} target="_blank" rel="noreferrer">
          {image.source.title}
        </a>
        , NASA and ESA. Colours are added; the instruments record brightness only.
      </figcaption>
    </figure>
  );
}
