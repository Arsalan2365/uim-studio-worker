// QA stills without re-bundling per frame. Run from 00-setup/engine:
//   node ../tools/stills.mjs <CompositionId> <outDir> <sec> [sec ...]      (half-res jpgs f_<sec>.jpg)
import fs from "node:fs"; import path from "node:path"; import { createRequire } from "node:module";
const require = createRequire(path.resolve("package.json")); // resolve Remotion from the engine (cwd), not from tools/
const { bundle } = require("@remotion/bundler"); const { renderStill, selectComposition } = require("@remotion/renderer");
const [id, out, ...rest] = process.argv.slice(2); const secs = rest.map(Number); fs.mkdirSync(out, { recursive: true });
let browserExecutable; try { const c = fs.readdirSync("/opt/pw-browsers").filter((d) => d.startsWith("chromium_headless_shell-")).map((d) => { const b = `/opt/pw-browsers/${d}`; const sub = fs.readdirSync(b).find((x) => x.startsWith("chrome-headless-shell")); return sub ? `${b}/${sub}/chrome-headless-shell` : ""; }); browserExecutable = c.find((p) => p && fs.existsSync(p)); } catch { /* Remotion downloads its own */ }
const serveUrl = await bundle({ entryPoint: path.resolve("src/index.ts") });
const composition = await selectComposition({ serveUrl, id, browserExecutable });
for (const s of secs) { const t0 = Date.now(); await renderStill({ composition, serveUrl, frame: Math.min(composition.durationInFrames - 1, Math.round(s * 30)), output: `${out}/f_${s.toFixed(2).padStart(6, "0")}.jpg`, imageFormat: "jpeg", jpegQuality: 82, scale: 0.5, browserExecutable }); console.log(`${s}s ${Date.now() - t0} ms`); }
