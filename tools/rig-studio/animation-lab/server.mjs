import { createServer } from "node:http";
import { createReadStream, statSync } from "node:fs";
import { extname } from "node:path";

const host = "127.0.0.1:" + Number(process.env.AIKO_LAB_PORT || 5189);
const types = {
  ".html": "text/html",
  ".css": "text/css",
  ".js": "text/javascript",
  ".json": "application/json",
  ".png": "image/png",
};
createServer((req, res) => {
  const path = req.url.split("?")[0];
  const name = path === "/" ? "index.html" : path.slice(1);
  if (
    req.headers.host !== host ||
    req.method !== "GET" ||
    !/^(?:avatar\/(?:Alexia\.8192\/)?[\w.-]+|index\.html|lab\.(?:js|css)|live2d(?:cubismcore)?\.min\.js|(?:preview|profile)\.json)$/.test(
      name,
    ) ||
    name.includes("..")
  ) {
    res.writeHead(404).end();
    return;
  }
  const file = "/sandbox/site/" + name;
  const stat = statSync(file, { throwIfNoEntry: false });
  if (!stat?.isFile()) {
    res.writeHead(404).end();
    return;
  }
  res.writeHead(200, {
    "Content-Type": types[extname(name)] || "application/octet-stream",
    "Content-Length": stat.size,
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy":
      "default-src 'self'; connect-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'",
    "Cache-Control": "no-store",
  });
  createReadStream(file)
    .on("error", () => res.destroy())
    .pipe(res);
}).listen(8080, "0.0.0.0");
