/// <reference types="vitest/config" />
// The desk builds into ../lgm/web, the folder the controller Sprite serves as static files.
// Relative URLs (base './') so the same files work under the replay site's sub-path too.
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

const API = process.env.LGM_DEV_API ?? 'http://127.0.0.1:8080';

export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss()],
  build: {
    outDir: '../lgm/web',
    // lgm/web also holds nights.json, replay.json and the other data files: never wipe it
    emptyOutDir: false,
    assetsDir: 'assets',
    target: 'es2022',
    chunkSizeWarningLimit: 900,
  },
  // dev: the page from Vite; the committed art, the data and the API from a local `lgm serve`
  server: {
    proxy: Object.fromEntries(
      ['/api', '/auth', '/mcp', '/audit', '/art', '/nights.json', '/replay.json', '/live-receipts.json', '/scoreboard.json'].map(p => [
        p,
        API,
      ]),
    ),
  },
  test: { include: ['src/**/*.test.ts', 'art-src/**/*.test.mjs'] },
});
