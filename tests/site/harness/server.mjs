import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";

export const repoRoot = fileURLToPath(new URL("../../../", import.meta.url));
const types = {
  ".html": "text/html", ".css": "text/css", ".mjs": "text/javascript", ".js": "text/javascript",
  ".json": "application/json", ".woff2": "font/woff2", ".wasm": "application/wasm",
};

/**
 * Serve a folder on a free local port: { origin, log, connections(), close }.
 * log holds { method, url, headers, body } of every request; connections() counts opened sockets,
 * so that an attempt which never becomes a request is noticed as well.
 */
export async function serve(root) {
  const log = [];
  let connections = 0;
  const server = createServer(async (request, response) => {
    const entry = { method: request.method, url: request.url, headers: request.headers, body: "" };
    log.push(entry);
    request.on("data", (chunk) => { entry.body += chunk; });
    const path = normalize(decodeURIComponent(new URL(request.url, "http://x").pathname));
    try {
      const file = join(root, path.endsWith("/") ? `${path}index.html` : path);
      const body = await readFile(file);
      response.writeHead(200, {
        "content-type": types[extname(file)] ?? "application/octet-stream",
        "cache-control": "max-age=600",
      });
      response.end(body);
    } catch {
      response.writeHead(404).end();
    }
  });
  server.on("connection", () => { connections += 1; });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return {
    origin: `http://127.0.0.1:${server.address().port}`,
    log,
    connections: () => connections,
    close: () => new Promise((resolve) => {
      server.closeAllConnections();
      server.close(resolve);
    }),
  };
}
