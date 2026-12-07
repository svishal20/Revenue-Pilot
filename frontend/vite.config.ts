import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 58204,
    host: true,
    // Local dev only: Vite's default Host-header allowlist rejects any
    // request whose Host doesn't look like localhost/127.0.0.1 (e.g. a
    // preview/tunnel proxy forwarding its own domain), returning 403
    // "Blocked request" instead of the app. This is a dev convenience
    // opt-out, not a production setting -- `vite build`/`vite preview`
    // (below) is what actually ships.
    allowedHosts: true,
  },
  preview: {
    port: 58204,
    host: true,
    allowedHosts: true,
  },
})
