import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // Load `.env` from the repository root, not from `frontend/`.
  // This keeps a single `.env` file as the source of truth for both
  // frontend and backend during local development.
  envDir: "..",
  server: {
    host: "0.0.0.0",
    port: 5173,
    strictPort: true,
  },
  preview: {
    host: "0.0.0.0",
    port: 5173,
    strictPort: true,
  },
});