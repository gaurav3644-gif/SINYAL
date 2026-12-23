import type { NextConfig } from "next";

const backend = process.env.DJANGO_ORIGIN || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  trailingSlash: true,
  async rewrites() {
    return {
      beforeFiles: [
        { source: "/static/:path*", destination: `${backend}/static/:path*` },
        { source: "/template/:name.csv", destination: `${backend}/template/:name.csv` },
        { source: "/frontend/:path*", destination: `${backend}/frontend/:path*/` },
        { source: "/peta/data/", destination: `${backend}/peta/data/` },
        { source: "/peta/geo/", destination: `${backend}/peta/geo/` },
        { source: "/prakiraan/provinsi/:code/", destination: `${backend}/prakiraan/provinsi/:code/` },
        { source: "/prakiraan/uji/", destination: `${backend}/prakiraan/uji/` },
      ],
      afterFiles: [],
      fallback: [{ source: "/:path*", destination: `${backend}/:path*/` }],
    };
  },
};

export default nextConfig;
