import { defineConfig } from "vite";
import { cpSync, mkdirSync } from "node:fs";

// Ship PDF.js's standard fonts with the worker, not from a CDN.
export default defineConfig({
  server: { host: "127.0.0.1" },
  preview: { host: "127.0.0.1" },
  plugins: [
    {
      name: "offline-assets",
      closeBundle() {
        cpSync(
          "node_modules/pdfjs-dist/standard_fonts",
          "dist/standard_fonts",
          { recursive: true },
        );
        mkdirSync("dist/licenses", { recursive: true });
        for (const lib of [
          "react",
          "react-dom",
          "scheduler",
          "lucide-react",
          "pdfjs-dist",
          "@fontsource-variable/public-sans",
        ]) {
          cpSync(
            "node_modules/" + lib + "/LICENSE",
            "dist/licenses/" + lib.split("/").pop() + ".txt",
          );
        }
      },
    },
  ],
});
