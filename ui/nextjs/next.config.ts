import path from "node:path";
import type { NextConfig } from "next";

// Awalan alamat bila UI dibuka di bawah sub-path, mis. lewat proxy code-server (/absproxy/3000).
// Kosong = dibuka di root (http://localhost:3000), perilaku bawaan.
const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH || "";

const nextConfig: NextConfig = {
  basePath: BASE_PATH || undefined,
  cacheComponents: true,
  partialPrefetching: true,
  // ada package-lock.json lain di folder home; tetapkan akar proyek ke folder ini
  turbopack: { root: path.resolve(__dirname) },
};

export default nextConfig;
