// A scene written as a Remotion component, rendered with the Remotion the editor already has installed.
//   node rscene.mjs <remotion dir> <entry.tsx> <public dir> <out.mp4> <workers> [--still <frame> <out.png>]
// The scene lives in the video's own folder, outside the editor's Remotion project, so the packages are loaded from
// that project by path and webpack is told to look there for what the scene imports.
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const [remDir, entry, publicDir, out, workers, ...rest] = process.argv.slice(2);
const req = createRequire(path.join(path.resolve(remDir), "package.json"));
const { bundle } = req("@remotion/bundler");
const { renderMedia, renderStill, selectComposition } = req("@remotion/renderer");
const mods = path.join(path.resolve(remDir), "node_modules");

const serveUrl = await bundle({
  entryPoint: path.resolve(entry),
  publicDir: fs.existsSync(publicDir) ? path.resolve(publicDir) : undefined,
  webpackOverride: (c) => ({ ...c, resolve: { ...c.resolve, modules: [mods, ...((c.resolve || {}).modules || ["node_modules"])] } }),
});
process.on("exit", () => { try { fs.rmSync(serveUrl, { recursive: true, force: true }); } catch {} });
const composition = await selectComposition({ serveUrl, id: "RScene" });
if (rest[0] === "--still") {
  await renderStill({ serveUrl, composition, output: path.resolve(rest[2]), frame: Math.min(Number(rest[1]), composition.durationInFrames - 1) });
} else {
  let at = 0;
  await renderMedia({
    serveUrl, composition, codec: "h264", outputLocation: path.resolve(out), concurrency: Math.max(1, Number(workers) || 1),
    timeoutInMilliseconds: 120000, crf: 16,
    onProgress: ({ renderedFrames }) => { const now = Date.now(); if (now - at > 1000) { at = now; console.log(`Rendered ${renderedFrames}/${composition.durationInFrames}`); } },
  });
}
console.log("RSCENE ok");
