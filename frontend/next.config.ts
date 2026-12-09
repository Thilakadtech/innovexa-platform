import type { NextConfig } from "next";

// The browser talks only to this Next.js server; /api/* is proxied to the FastAPI backend on the same
// machine. Set NEXT_PUBLIC_API_URL to an empty value to use it, so other computers on the network only
// need port 3000 and the backend can stay on 127.0.0.1.
const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // Dev server only: hosts (e.g. this PC's LAN IP) allowed to load the dev bundle from another computer.
  allowedDevOrigins: (process.env.ALLOWED_DEV_ORIGINS ?? "").split(",").map((s) => s.trim()).filter(Boolean),
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
