"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError } from "@/lib/api-client";

export type RequestState<T> =
  | { status: "loading" }
  | { status: "ready"; data: T }
  | { status: "failed"; error: ApiError };

/**
 * Run a request on mount, on retry, and when the request function changes. With refreshMs it
 * runs again in that rhythm while the page is visible, keeping the last answer on screen.
 */
export function useRequest<T>(request: (signal: AbortSignal) => Promise<T>, refreshMs?: number) {
  const [state, setState] = useState<RequestState<T>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [current, setCurrent] = useState(() => request);
  if (current !== request) {
    setCurrent(() => request);
    setState({ status: "loading" });
  }

  useEffect(() => {
    const controller = new AbortController();
    request(controller.signal)
      .then((data) => setState({ status: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const known = error instanceof ApiError ? error : new ApiError("Unreadable answer.", null);
        setState({ status: "failed", error: known });
      });
    return () => controller.abort();
  }, [request, attempt]);

  useEffect(() => {
    if (!refreshMs) return;
    const timer = setInterval(() => {
      if (!document.hidden) setAttempt((n) => n + 1);
    }, refreshMs);
    return () => clearInterval(timer);
  }, [refreshMs]);

  const retry = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((n) => n + 1);
  }, []);
  return { state, retry };
}
