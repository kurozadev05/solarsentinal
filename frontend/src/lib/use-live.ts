"use client";

import { useCallback } from "react";

import { getLive, LIVE_REFRESH, type LiveRows } from "@/lib/live-api";
import { useRequest } from "@/lib/use-request";

export function useLive<K extends keyof LiveRows>(name: K) {
  const load = useCallback((signal: AbortSignal) => getLive(name, signal), [name]);
  return useRequest(load, LIVE_REFRESH).state;
}
