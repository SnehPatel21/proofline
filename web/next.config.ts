import type { NextConfig } from "next";

const config: NextConfig = {
  output: "export",
  trailingSlash: true,
  basePath: process.env.NEXT_PUBLIC_BASE_PATH ?? "",
  images: { unoptimized: true },
  // The repository root holds the data files, and it has no package.json of its own.
  turbopack: { root: import.meta.dirname },
  agentRules: false,        // the development server would write a file into this folder
};

export default config;
