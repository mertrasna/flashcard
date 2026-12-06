import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development (`npm run dev`), Vite serves the frontend on :5173 and
// forwards /api calls to the FastAPI backend on :8000.
// In production there is no Vite: FastAPI serves the built files itself.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": "http://localhost:8000" },
  },
});
