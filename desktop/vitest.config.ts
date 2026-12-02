import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

/**
 * Renderer unit tests.
 *
 * Kept separate from `vite.config.ts` so the build config stays focused on
 * bundling (and so `vite build` never needs the test toolchain).
 *
 * These tests run in jsdom against hooks and the API client. They deliberately
 * stop at the renderer boundary — the backend contract is covered by pytest,
 * and driving a real Electron window belongs in a separate E2E suite.
 */
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    restoreMocks: true,
    clearMocks: true,
  },
});
