import type { NextConfig } from 'next';

// Static export: FastAPI serves out/ from the same origin (no Node at runtime).
const config: NextConfig = {
  agentRules: false,
  output: 'export',
  trailingSlash: true,
  images: { unoptimized: true },
};

export default config;
