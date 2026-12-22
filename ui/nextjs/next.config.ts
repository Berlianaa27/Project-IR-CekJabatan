import path from "node:path";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // ada package-lock.json lain di folder home; tetapkan akar proyek ke folder ini
  turbopack: { root: path.resolve(__dirname) },
};

export default nextConfig;
