import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In dev, proxy API routes to the FastAPI server so cookies are same-origin.
const API = process.env.VITE_API_BASE || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/flags": { target: API, changeOrigin: true },
      "/pages": { target: API, changeOrigin: true },
      "/suggestions": { target: API, changeOrigin: true },
      "/auth": { target: API, changeOrigin: true },
      "/jobs": { target: API, changeOrigin: true },
      "/healthz": { target: API, changeOrigin: true },
    },
  },
});
