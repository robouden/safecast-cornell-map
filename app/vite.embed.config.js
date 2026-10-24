// Vite config for the Measurement Insights embed (T-010): one IIFE file,
// dist-embed/safecast-insights.js, that the HTML prototype loads next to
// itself. Run through scripts/build-insights-preview.mjs, which sets and
// checks VITE_API_BASE; the SPA build (vite.config.js) is unchanged.
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  // Library mode does not replace process.env.NODE_ENV; React needs it.
  // Relative asset URLs: the MapLibre worker chunk (assets/*.js) is found next to
  // safecast-insights.js wherever the prototype is served from.
  base: './',
  define: { 'process.env.NODE_ENV': JSON.stringify('production') },
  build: {
    outDir: 'dist-embed',
    emptyOutDir: true,
    rollupOptions: {
      // The map code is loaded with dynamic import(); an IIFE can only be one file.
      output: { inlineDynamicImports: true },
    },
    lib: {
      entry: 'insights-embed.jsx',
      name: 'SafecastInsights',
      formats: ['iife'],
      fileName: () => 'safecast-insights.js',
    },
  },
});
