import { defineConfig } from "@decky/rollup";

// Decky's rollup preset bundles src/index.tsx -> dist/index.js with the right
// externals (react, @decky/*) for injection into Steam's CEF.
export default defineConfig();
