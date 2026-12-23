import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const apiProxyTarget = process.env.API_PROXY_TARGET || 'http://127.0.0.1:8001';

export default defineConfig({
  plugins: [react()],
  // Keep local development and production-preview behaviour aligned with the
  // single-origin Render deployment. FastAPI is started by run-web-api.ps1.
  server: {
    host: '127.0.0.1',
    port: 3000,
    strictPort: true,
    proxy: { '/api': { target: apiProxyTarget, changeOrigin: false } },
  },
  preview: {
    host: '127.0.0.1',
    port: 4173,
    strictPort: true,
    proxy: { '/api': { target: apiProxyTarget, changeOrigin: false } },
  },
});
