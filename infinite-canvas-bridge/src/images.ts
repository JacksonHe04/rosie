import type { IncomingMessage, ServerResponse } from "node:http";
import { parseMultipart } from "./multipart.js";
import { listModels, runModelSync } from "./vidmuse.js";
import { readJsonBody, sendJson } from "./httputil.js";

export function buildImageParam(model: string, prompt: string, refPaths: string[]): object {
  return { model_name: model, prompt, ...(refPaths.length ? { image_urls: refPaths } : {}) };
}

async function urlToB64(url: string): Promise<string> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`下载结果失败 ${res.status}：${url}`);
  return Buffer.from(await res.arrayBuffer()).toString("base64");
}

function openAiImageResponse(b64List: string[]) {
  return { created: Math.floor(Date.now() / 1000), data: b64List.map((b64_json) => ({ b64_json })) };
}

function errorResponse(res: ServerResponse, e: unknown) {
  sendJson(res, 500, { error: { message: e instanceof Error ? e.message : String(e) } });
}

export async function handleModels(res: ServerResponse): Promise<void> {
  try {
    const [image, video] = await Promise.all([listModels("image"), listModels("video")]);
    sendJson(res, 200, { object: "list", data: [...image, ...video].map((id) => ({ id, object: "model" })) });
  } catch (e) {
    errorResponse(res, e);
  }
}

export async function handleGenerations(req: IncomingMessage, res: ServerResponse): Promise<void> {
  try {
    const body = await readJsonBody(req);
    const model = String(body.model || "");
    const prompt = String(body.prompt || "");
    if (!model || !prompt) return sendJson(res, 400, { error: { message: "model 与 prompt 必填" } });
    const { urls } = await runModelSync(buildImageParam(model, prompt, []));
    const data = await Promise.all(urls.map(urlToB64));
    sendJson(res, 200, openAiImageResponse(data));
  } catch (e) {
    errorResponse(res, e);
  }
}

export async function handleEdits(req: IncomingMessage, res: ServerResponse): Promise<void> {
  try {
    const { fields, files } = await parseMultipart(req);
    const model = fields.model || "";
    const prompt = fields.prompt || "";
    if (!model || !prompt) return sendJson(res, 400, { error: { message: "model 与 prompt 必填" } });
    const refPaths = files.filter((f) => f.field === "image" || f.field === "image[]").map((f) => f.path);
    const { urls } = await runModelSync(buildImageParam(model, prompt, refPaths));
    const data = await Promise.all(urls.map(urlToB64));
    sendJson(res, 200, openAiImageResponse(data));
  } catch (e) {
    errorResponse(res, e);
  }
}
