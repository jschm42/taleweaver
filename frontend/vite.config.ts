import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'
import { libraryCoverCsp } from './vite-plugins/libraryCoverCsp.ts'
import { thirdPartyLicenses } from './vite-plugins/thirdPartyLicenses.ts'

export default defineConfig(({ mode }) => {
  const frontendEnv = loadEnv(mode, fileURLToPath(new URL('./', import.meta.url)), '')
  const repoEnv = loadEnv(mode, fileURLToPath(new URL('../', import.meta.url)), '')

  const backendPort = frontendEnv.BACKEND_PORT || repoEnv.BACKEND_PORT || '8000'
  const frontendPort = parseInt(frontendEnv.FRONTEND_PORT || repoEnv.FRONTEND_PORT || '5173', 10)
  // Still login background and no music, e.g. for a dev instance used over Remote Desktop
  // (src/utils/reducedEffects.ts). Read from frontend/.env*, the repository .env or the shell.
  const reducedEffects =
    frontendEnv.VITE_REDUCED_EFFECTS || frontendEnv.REDUCED_EFFECTS || repoEnv.REDUCED_EFFECTS || ''
  // Like the backend's CSP header, img-src allows any https host here: the meta tag in
  // index.html holds the exact list (see vite-plugins/libraryCoverCsp.ts).
  const cspHeader = "default-src 'self'; script-src 'self' 'unsafe-eval' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net; img-src 'self' data: blob: https:; font-src 'self' data: https://cdnjs.cloudflare.com; connect-src 'self' ws: wss: https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; media-src 'self' data: blob: https: http://localhost:* http://127.0.0.1:*; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"

  return {
    plugins: [
      vue(),
      libraryCoverCsp(backendPort),
      thirdPartyLicenses(fileURLToPath(new URL('./', import.meta.url))),
    ],
    define: {
      'import.meta.env.VITE_REDUCED_EFFECTS': JSON.stringify(reducedEffects),
    },
    build: {
      rollupOptions: {
        output: {
          manualChunks(id) {
            if (id.includes('node_modules/vue/') || id.includes('node_modules/vue-router/')) {
              return 'vendor-vue'
            }
            if (id.includes('node_modules/dagre/')) {
              return 'vendor-graph'
            }
            if (id.includes('node_modules/dompurify/')) {
              return 'vendor-sanitize'
            }
            if (id.includes('node_modules/lucide-vue-next/')) {
              return 'vendor-icons'
            }
          },
        },
      },
    },
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url)),
      },
    },
    server: {
      port: frontendPort,
      // Fail instead of silently moving to another port: the backend's CORS origin and
      // the run scripts rely on FRONTEND_PORT from .env.
      strictPort: true,
      proxy: {
        // Proxy REST API calls to the FastAPI backend
        '/api': {
          target: `http://127.0.0.1:${backendPort}`,
          changeOrigin: true,
        },
        // Proxy WebSocket connections
        '/ws': {
          target: `ws://127.0.0.1:${backendPort}`,
          ws: true,
          changeOrigin: true,
        },
        // Proxy media assets from backend data directory
        '/data': {
          target: `http://127.0.0.1:${backendPort}`,
          changeOrigin: true,
        },
        // Proxy backend catalog images only.
        '/assets/catalog': {
          target: `http://127.0.0.1:${backendPort}`,
          changeOrigin: true,
        },
        // Proxy shipped default Talewyrd card & deck artwork.
        '/card-art': {
          target: `http://127.0.0.1:${backendPort}`,
          changeOrigin: true,
        },
      },
    },
    preview: {
      port: 4173,
      proxy: {
        '/api': {
          target: `http://127.0.0.1:${backendPort}`,
          changeOrigin: true,
        },
        '/ws': {
          target: `ws://127.0.0.1:${backendPort}`,
          ws: true,
          changeOrigin: true,
        },
        '/data': {
          target: `http://127.0.0.1:${backendPort}`,
          changeOrigin: true,
        },
        // Proxy backend catalog images only.
        '/assets/catalog': {
          target: `http://127.0.0.1:${backendPort}`,
          changeOrigin: true,
        },
        '/card-art': {
          target: `http://127.0.0.1:${backendPort}`,
          changeOrigin: true,
        },
      },
      headers: {
        'Content-Security-Policy': cspHeader,
        'X-Frame-Options': 'DENY',
      },
    },
  }
})
