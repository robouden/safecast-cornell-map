import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.test.js', 'tests/**/*.test.jsx'],
    // Process CSS so `?inline` imports (insights-embed.jsx) return the real text.
    css: true,
  },
});
