import { build } from "../../../web/node_modules/esbuild/lib/main.js";
import { mkdir, copyFile, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { resolve, dirname } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../../..");
const out = resolve(here, "../private/animation-lab");
const study = resolve(here, "../private/aiko-flow");
const base = resolve(root, "data/personas/active/Alexia");
await mkdir(out, { recursive: true });
await build({
  entryPoints: [resolve(here, "lab.tsx")],
  outfile: resolve(out, "lab.js"),
  bundle: true,
  platform: "browser",
  format: "esm",
  jsx: "automatic",
  nodePaths: [resolve(root, "web/node_modules")],
  alias: { "@": resolve(root, "web/src") },
  define: { "import.meta.env": "{}", "process.env.NODE_ENV": '"production"' },
  minify: true,
});
const entry = "Alexia.model3.json";
const { FileReferences: r } = JSON.parse(await readFile(resolve(base, entry), "utf8"));
const files = [
  entry,
  r.Moc,
  r.Physics,
  r.DisplayInfo,
  ...r.Textures,
  ...r.Expressions.map((x) => x.File),
  ...Object.values(r.Motions)
    .flat()
    .map((x) => x.File),
];
for (const name of new Set(files)) {
  if (
    !/^(?:Alexia\.8192\/texture_\d+\.png|Alexia\.(?:model3\.json|moc3|physics3\.json|cdi3\.json)|\w+\.(?:exp3|motion3)\.json)$/.test(
      name,
    )
  )
    throw Error("Unexpected model reference");
  const dest = resolve(out, "avatar", name);
  await mkdir(dirname(dest), { recursive: true });
  await copyFile(resolve(base, name), dest);
}
for (const name of ["live2d.min.js", "live2dcubismcore.min.js"])
  await copyFile(resolve(root, "web/public/live2d", name), resolve(out, name));
const { profile } = JSON.parse(await readFile(resolve(study, "profile.json"), "utf8"));
await writeFile(resolve(out, "profile.json"), JSON.stringify(profile));
await copyFile(resolve(study, "preview.json"), resolve(out, "preview.json"));
await copyFile(resolve(here, "index.html"), resolve(out, "index.html"));
console.log("Prepared private, static test files in", out);
