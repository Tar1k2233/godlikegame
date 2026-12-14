import type { NextConfig } from "next";

// Усі сторінки персональні (залежать від того, хто увійшов), тому кешування сторінок вимкнене.
const nextConfig: NextConfig = {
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
