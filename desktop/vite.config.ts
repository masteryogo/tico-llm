import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: {
    port: 1420,
    strictPort: true,
    watch: {
      // The dev server watches the project root, and `src-tauri/target` is
      // inside it: cargo rewrites `tico_desktop.exe` there on every rebuild,
      // and a watcher that opens the file mid-write dies with EBUSY, taking
      // `tauri dev` down with it. Nothing under src-tauri can trigger an HMR
      // update anyway - the Rust side has its own watcher.
      ignored: ["**/src-tauri/**"],
    },
  },
});
