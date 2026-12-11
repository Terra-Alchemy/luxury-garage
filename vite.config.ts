import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';

// Relative base so the build runs from any host or folder (Cloudflare, an artifact, a file share).
// No Cloudflare Vite plugin: that is for Workers, and this is a Pages site (wrangler.toml), whose
// deploy would otherwise follow the Workers config the plugin writes into dist/.
export default defineConfig({
  base: './',
  plugins: [react()],
  server: {port: 5175},
  build: {chunkSizeWarningLimit: 1000},
});
