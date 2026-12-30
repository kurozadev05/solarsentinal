"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import styles from "./site-header.module.css";

const PAGES = [
  ["/", "Simulator"],
  ["/live", "Live"],
  ["/observations", "NASA data"],
  ["/status", "Service status"],
] as const;

export function SiteHeader({ children }: { children?: ReactNode }) {
  const path = usePathname();
  return (
    <header className={styles.header}>
      <h1>Solar Sentinel</h1>
      <div className={styles.about}>{children}</div>
      <nav aria-label="Pages">
        {PAGES.map(([href, name]) => (
          <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>
            {name}
          </Link>
        ))}
      </nav>
    </header>
  );
}
