import type { Metadata } from "next";

import { Observations } from "@/features/observations/observations";

// The page starts with the current date, so it cannot be built in advance.
export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "NASA data, Solar Sentinel" };

export default function ObservationsPage() {
  return <Observations />;
}
