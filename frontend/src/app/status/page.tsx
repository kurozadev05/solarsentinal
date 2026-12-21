import type { Metadata } from "next";
import Link from "next/link";

import { SystemStatus } from "@/features/system-status/system-status";

import styles from "./status.module.css";

export const metadata: Metadata = { title: "Service status, Solar Sentinel" };

export default function StatusPage() {
  return (
    <main className={styles.page}>
      <h1>Service status</h1>
      <SystemStatus />
      <p>
        &ldquo;AI: not ready&rdquo; means that no 24-hour forecast model is loaded. The strength classifier used by the
        simulator can still work.
      </p>
      <Link href="/">Back to the simulator</Link>
    </main>
  );
}
