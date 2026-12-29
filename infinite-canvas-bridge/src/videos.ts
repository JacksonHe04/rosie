import { createReadStream } from "node:fs";
import type { IncomingMessage, ServerResponse } from "node:http";
import { PORT } from "./config.js";
import { sendJson } from "./httputil.js";
import { parseMultipart, type ParsedFile } from "./multipart.js";
import { pendingQueries, saveTempVideo, scheduleCleanup, tasks } from "./tasks.js";
import { queryResult, submitAsync } from "./vidmuse.js";

export function buildVideoParam(fields: Record<string, string>, files: ParsedFile[]): object {
  const model = fields.model || "";
  const prompt = fields.prompt || "";
  const mode = fields.mode || "reference";
  const images = files.filter((f) => f.field === "image[]");
  const first = files.find((f) => f.field === "first_frame");
  const last = files.find((f) => f.field === "last_frame");
  const video = files.find((f) => f.field === "video[]");
  const audio = files.find((f) => f.field === "audio[]");

  const param: Record<string, unknown> = { model_name: model, prompt };
  if (mode === "frames" || first) {
    param.image_urls = [first?.path, last?.path].filter((p): p is string => Boolean(p));
    // 上游接口要求显式 generation_type：单图=首帧生视频，双图=首尾帧
    param.generation_type = first && last ? "images_to_video" : "image_to_video";
  } else {
    const elements: Array<Record<string, unknown>> = [];
    if (images.length) elements.push({ reference_image_urls: images.map((f) => f.path) });
    if (video) elements.push({ video_url: video.path });
    if (elements.length) param.elements = elements;
    param.generation_type = elements.length ? "reference_to_video" : "text_to_video";
  }
  if (audio) param.audios = [{ url: audio.path }];
  if (fields.seconds) {
    const seconds = parseInt(fields.seconds, 10);
    if (Number.isFinite(seconds) && seconds > 0) param.duration = seconds;
  }
  if (fields.generate_audio) param.generate_audio = fields.generate_audio === "true";
  return param;
}

function contentUrl(id: string) {
  return `http://127.0.0.1:${PORT}/v1/videos/${encodeURIComponent(id)}/content`;
}

export async function handleVideoCreate(req: IncomingMessage, res: ServerResponse): Promise<void> {
  try {
    const { fields, files, dir } = await parseMultipart(req);
    const model = fields.model || "";
    const prompt = fields.prompt || "";
    if (!model || !prompt) return sendJson(res, 400, { error: { message: "model 与 prompt 必填" } });
    const taskId = await submitAsync(buildVideoParam(fields, files));
    tasks.set(taskId, { status: "pending", dir });
    console.log(`[bridge] video task created id=${taskId} model=${model}`);
    sendJson(res, 200, { id: taskId, status: "pending" });
  } catch (e) {
    sendJson(res, 500, { error: { message: e instanceof Error ? e.message : String(e) } });
  }
}

export async function handleVideoPoll(id: string, res: ServerResponse): Promise<void> {
  const task = tasks.get(id);
  if (!task) return sendJson(res, 404, { error: { message: `未知任务 ${id}（桥可能已重启）` } });
  if (task.status === "pending") {
    // 并发轮询去重：同任务只跑一次查询，其余等待结果
    let query = pendingQueries.get(id);
    if (!query) {
      query = (async () => {
        const current = tasks.get(id);
        if (!current || current.status !== "pending") return;
        const result = await queryResult(id);
        if (result.state === "completed") {
          try {
            current.file = await saveTempVideo(result.urls[0], current.dir);
            current.status = "completed";
          } catch (e) {
            current.status = "failed";
            current.error = e instanceof Error ? e.message : String(e);
          }
        } else if (result.state === "failed") {
          current.status = "failed";
          current.error = "vidmuse 任务失败";
        }
      })();
      pendingQueries.set(id, query);
      void query.finally(() => pendingQueries.delete(id));
    }
    await query;
  }
  if (task.status === "completed") {
    sendJson(res, 200, { id, status: "completed", url: contentUrl(id) });
  } else if (task.status === "failed") {
    sendJson(res, 200, { id, status: "failed", error: { message: task.error || "生成失败" } });
  } else {
    sendJson(res, 200, { id, status: "pending" });
  }
}

export function handleVideoContent(id: string, res: ServerResponse): void {
  const task = tasks.get(id);
  if (!task?.file) return sendJson(res, 404, { error: { message: "视频尚未就绪（或已过清理时间）" } });
  res.writeHead(200, { "Content-Type": "video/mp4" });
  const stream = createReadStream(task.file);
  stream.pipe(res);
  stream.on("close", () => scheduleCleanup(id));
}
