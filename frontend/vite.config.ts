import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

// FastAPI v2 = :8000, Prometheus = :9090
// Edge MJPEG = :8001~ (cameras.json 각 카메라 source URL 그대로 직접 호출)
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
      "/prom": {
        target: "http://localhost:9090",
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/prom/, ""),
      },
    },
  },
});
