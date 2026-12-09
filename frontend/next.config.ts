import type { NextConfig } from "next";

// The browser talks only to this Next.js server; /api/* is proxied to the FastAPI backend on the same
// machine. Set NEXT_PUBLIC_API_URL to an empty value to use it, so other computers on the network only
// need port 3000 and the backend can stay on 127.0.0.1.
// On Render the backend is a separate web service: render.yaml passes its public hostname as BACKEND_HOST.
// BACKEND_URL (full URL) wins if set. Rewrites are fixed at build time, so either must exist during `next build`.
const BACKEND_URL =
  process.env.BACKEND_URL ||
  (process.env.BACKEND_HOST ? `https://${process.env.BACKEND_HOST}` : "http://127.0.0.1:8000");
if (process.env.RENDER && BACKEND_URL.includes("127.0.0.1")) {
  throw new Error("On Render, set BACKEND_URL (or BACKEND_HOST) to the backend service before building.");
}
// Hosted builds always use the same-origin proxy (the browser never calls the backend directly).
if (process.env.RENDER && process.env.NEXT_PUBLIC_API_URL === undefined) {
  process.env.NEXT_PUBLIC_API_URL = "";
}

const nextConfig: NextConfig = {
  // Shown on the sign-in page so you can tell which commit is live (Render sets RENDER_GIT_COMMIT at build).
  env: { NEXT_PUBLIC_BUILD_ID: (process.env.RENDER_GIT_COMMIT ?? "local").slice(0, 7) },
  cacheComponents: true,
  partialPrefetching: true,
  // A sleeping free-tier backend takes about a minute to wake; don't fail the proxied request first.
  experimental: { proxyTimeout: 120_000 },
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
