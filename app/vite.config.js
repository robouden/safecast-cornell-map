// Vite config for the Safecast SPA.
//
// base: './' keeps every emitted asset URL RELATIVE to index.html. Posit
// Connect serves static content from a vanity path (/safecast/ in prod,
// /safecast-dev/ in dev) and, behind a fronting domain, from yet another
// prefix. An absolute '/assets/...' href would 404 under every one of those.
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  base: './',
  plugins: [react()],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
});
