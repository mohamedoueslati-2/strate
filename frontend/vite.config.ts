import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const root = fileURLToPath(new URL("../", import.meta.url));
const ports = loadEnv("development", root, ["API_PORT", "FRONTEND_PORT"]);
const local = { host: "127.0.0.1", port: Number(ports.FRONTEND_PORT || 3010), strictPort: true };

export default defineConfig({
  plugins: [react(), tailwindcss()],
  define: {
    "import.meta.env.VITE_API_URL": JSON.stringify(
      process.env.VITE_API_URL || `http://127.0.0.1:${ports.API_PORT || 8010}`
    ),
  },
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: local,
  preview: local,
});
