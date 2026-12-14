// Copies MediaPipe's WebAssembly runtime from node_modules into public/, so the browser
// loads it from this site (no third-party CDN). Runs before `dev` and `build`.
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const src = join(root, "node_modules", "@mediapipe", "tasks-vision", "wasm");
const dest = join(root, "public", "mediapipe");
mkdirSync(dest, { recursive: true });
for (const file of ["vision_wasm_internal.js", "vision_wasm_internal.wasm"]) {
  copyFileSync(join(src, file), join(dest, file));
}
console.log("MediaPipe runtime copied to public/mediapipe");
