import type { NextConfig } from "next";

const backendUrl = process.env.LAABH_BACKEND_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  async rewrites() {
    return ["/api/health", "/api/search", "/api/schemes/:path*"].map((path) => ({
      source: path,
      destination: new URL(path, backendUrl).href,
    }));
  },
};

export default config;
