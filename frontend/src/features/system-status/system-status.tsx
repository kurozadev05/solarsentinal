"use client";

import { useEffect, useState } from "react";

import { getReadiness } from "@/lib/api-client";

export function SystemStatus() {
  const [checks, setChecks] = useState<Record<string, string>>({ backend: "checking" });

  useEffect(() => {
    const controller = new AbortController();
    getReadiness(controller.signal)
      .then((readiness) => setChecks({ backend: "ok", ...readiness.checks }))
      .catch(() => {
        if (!controller.signal.aborted) setChecks({ backend: "unavailable" });
      });
    return () => controller.abort();
  }, []);

  return (
    <dl aria-label="Service status" aria-live="polite">
      {Object.entries(checks).map(([service, state]) => (
        <div key={service}>
          <dt>{service}</dt>
          <dd>{state.replace("_", " ")}</dd>
        </div>
      ))}
    </dl>
  );
}
