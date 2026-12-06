import {mkdirSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {defineConfig, type Plugin} from 'vite';
import react from '@vitejs/plugin-react';

import { cloudflare } from "@cloudflare/vite-plugin";

// Dev only: POST /__export saves the model the page sends (a GLB) to exports/garage.glb, so
// Blender can load the same procedural model the site renders.
const exportGLB = (): Plugin => ({
  name: 'export-glb',
  apply: 'serve',
  configureServer(server) {
    server.middlewares.use('/__export', (req, res) => {
      if (req.method !== 'POST') { res.statusCode = 405; res.end(); return; }
      const chunks: Buffer[] = [];
      req.on('data', c => chunks.push(c));
      req.on('end', () => {
        const dir = resolve(__dirname, 'exports');
        mkdirSync(dir, {recursive: true});
        const name = new URL(req.url ?? '/', 'http://x').searchParams.get('name') ?? 'garage.glb';
        const file = resolve(dir, /^[\w.-]+$/.test(name) ? name : 'garage.glb');
        writeFileSync(file, Buffer.concat(chunks));
        res.setHeader('content-type', 'application/json');
        res.end(JSON.stringify({file, bytes: Buffer.concat(chunks).length}));
      });
    });
  },
});

// Relative base so the build runs from any host or folder (Cloudflare, an artifact, a file share).
export default defineConfig({
  base: './',
  plugins: [react(), exportGLB(), cloudflare()],
  server: {port: 5175},
  build: {chunkSizeWarningLimit: 1000},
  worker: {format: 'es'},
});
