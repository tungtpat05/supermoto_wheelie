import { rideRoom } from './scripts/ride-room.ts'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), {
    name: 'ride-room',
    configureServer(server) { if (server.httpServer) rideRoom(server.httpServer) },
    configurePreviewServer(server) { if (server.httpServer) rideRoom(server.httpServer) },
  }],
  assetsInclude: ['**/*.glb'],
})
