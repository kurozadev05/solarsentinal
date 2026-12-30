import type { Metadata } from "next";
import type { ReactNode } from "react";

import "@fontsource/b612/latin-400.css";
import "@fontsource/b612/latin-700.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Solar Sentinel",
  description: "Solar activity monitoring, historical analysis and flare forecasting",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
