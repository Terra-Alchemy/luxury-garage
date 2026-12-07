import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';

import { cloudflare } from "@cloudflare/vite-plugin";

// Relative base so the build runs from any host or folder (Cloudflare, an artifact, a file share).
export default defineConfig({
  base: './',
  plugins: [react(), cloudflare()],
  server: {port: 5175},
  build: {chunkSizeWarningLimit: 1000},
});
