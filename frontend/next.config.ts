import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Pin the root so a lockfile in a parent folder cannot confuse Next.js.
  turbopack: { root: import.meta.dirname },
};

export default nextConfig;
