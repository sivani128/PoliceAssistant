// If the API address is fixed at build time, only that origin may be called. Otherwise the browser works the
// address out at run time (see src/lib/api.ts), so any http(s)/ws(s) origin is allowed for API calls.
const api = process.env.NEXT_PUBLIC_API_URL;
const connect = api
  ? `${new URL(api).origin} ${new URL(api).origin.replace(/^http/, "ws")}`
  : "http: https: ws: wss:";

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  reactStrictMode: true,
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          {
            key: "Content-Security-Policy",
            value: [
              "default-src 'self'",
              "script-src 'self' 'unsafe-inline'",
              "style-src 'self' 'unsafe-inline'",
              `connect-src 'self' ${connect}`,
              "img-src 'self' data: blob:",
              "media-src 'self' blob:",
              "worker-src 'self' blob:",
              "frame-ancestors 'none'",
            ].join("; "),
          },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "Permissions-Policy", value: "microphone=(self), camera=(), geolocation=()" },
          { key: "Cache-Control", value: "no-store" },
        ],
      },
    ];
  },
};
export default nextConfig;
