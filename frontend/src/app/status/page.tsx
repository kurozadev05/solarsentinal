import type { Metadata } from "next";

import { SiteHeader } from "@/components/site-header";
import { SystemStatus } from "@/features/system-status/system-status";

import styles from "./status.module.css";

export const metadata: Metadata = { title: "Service status, Solar Sentinel" };

export default function StatusPage() {
  return (
    <>
      <SiteHeader />
      <main className={styles.page}>
      <h2>Service status</h2>
      <SystemStatus />
      <p>
        &ldquo;AI: not ready&rdquo; means that no 24-hour forecast model is loaded. The strength classifier used by the
        simulator can still work.
      </p>
      </main>
    </>
  );
}
