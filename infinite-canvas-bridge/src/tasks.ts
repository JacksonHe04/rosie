import { writeFile, rm } from "node:fs/promises";
import path from "node:path";

export type TaskEntry = { status: "pending" | "completed" | "failed"; file?: string; dir: string; error?: string };
export const tasks = new Map<string, TaskEntry>();
/** 每任务进行中的查询 Promise，避免并发轮询重复 spawn CLI / 竞争写文件。 */
export const pendingQueries = new Map<string, Promise<void>>();

export async function saveTempVideo(url: string, dir: string): Promise<string> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`下载视频失败 ${res.status}：${url}`);
  const file = path.join(dir, "result.mp4");
  await writeFile(file, Buffer.from(await res.arrayBuffer()));
  return file;
}

/** 延迟清理：任务条目保留一段时间，避免平台取完内容后再次轮询 404。 */
export function scheduleCleanup(id: string, delayMs = 600_000): void {
  const timer = setTimeout(() => {
    const task = tasks.get(id);
    if (!task) return;
    void rm(task.dir, { recursive: true, force: true });
    tasks.delete(id);
  }, delayMs);
  timer.unref?.();
}
