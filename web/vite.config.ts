import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The backend lives at http://localhost:8000 by default. In dev we proxy API
// calls so the browser sees a single origin (and so VITE_API_URL can be left
// empty). In any other deployment set VITE_API_URL to the public API origin.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/v1": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
      "/healthz": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
