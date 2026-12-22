import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  base: './',
  plugins: [react()],
  build: {
    rolldownOptions: {
      // Two pages: the panel, and the den's Echo Show display at /echo-den.
      input: ['index.html', 'echo-den.html'],
      output: {
        codeSplitting: {
          // React changes far less often than the panel: in its own file it stays cached across
          // add-on updates, so an upgrade only re-downloads the app code. Only React is grouped;
          // a wider vendor group would drag lazily-used libraries (charts) into the first load.
          groups: [{ name: 'react', test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/ }],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    // Tests ignore stylesheets unless asked; layoutGuard.test.ts reads this one as text.
    css: { include: [/MaintenanceView\.css/] },
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        ws: true,
      },
    },
  },
})
