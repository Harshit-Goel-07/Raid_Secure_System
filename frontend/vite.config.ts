import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      "/auth": "http://127.0.0.1:8000",
      "/files": "http://127.0.0.1:8000",
      "/vault": "http://127.0.0.1:8000",
      "/audit": "http://127.0.0.1:8000",
      "/security": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000"
    }
  }
});
