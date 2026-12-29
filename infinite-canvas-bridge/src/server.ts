import { createServer } from "node:http";
import { HOST, PORT } from "./config.js";
import { applyCors, sendJson } from "./httputil.js";
import { handleEdits, handleGenerations, handleModels } from "./images.js";
import { handleVideoContent, handleVideoCreate, handleVideoPoll } from "./videos.js";

const server = createServer((req, res) => {
  if (!applyCors(req, res)) return sendJson(res, 403, { error: { message: "origin 不在白名单" } });
  if (req.method === "OPTIONS") {
    res.writeHead(204);
    return res.end();
  }
  const url = new URL(req.url || "/", `http://127.0.0.1:${PORT}`);
  const videoMatch = /^\/v1\/videos\/([^/]+)(\/content)?$/.exec(url.pathname);
  (async () => {
    if (url.pathname === "/health") return sendJson(res, 200, { ok: true });
    if (req.method === "GET" && url.pathname === "/v1/models") return handleModels(res);
    if (req.method === "POST" && url.pathname === "/v1/images/generations") return handleGenerations(req, res);
    if (req.method === "POST" && url.pathname === "/v1/images/edits") return handleEdits(req, res);
    if (req.method === "POST" && url.pathname === "/v1/videos") return handleVideoCreate(req, res);
    if (req.method === "GET" && videoMatch) {
      return videoMatch[2]
        ? handleVideoContent(decodeURIComponent(videoMatch[1]), res)
        : handleVideoPoll(decodeURIComponent(videoMatch[1]), res);
    }
    sendJson(res, 404, { error: { message: `未匹配路由 ${req.method} ${url.pathname}` } });
  })().catch((e) => sendJson(res, 500, { error: { message: e instanceof Error ? e.message : String(e) } }));
});

server.listen(PORT, HOST, () => console.log(`[bridge] listening on http://${HOST}:${PORT}`));
