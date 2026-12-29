import { spawn } from "node:child_process";

export type CliResult = { code: number; stdout: string; stderr: string };

export function runCli(args: string[], timeoutMs = 600_000): Promise<CliResult> {
  return new Promise((resolve, reject) => {
    const child = spawn("vidmuse", args, { stdio: ["ignore", "pipe", "pipe"] });
    let stdout = "";
    let stderr = "";
    const timer = setTimeout(() => child.kill("SIGKILL"), timeoutMs);
    child.stdout.on("data", (c: Buffer) => {
      stdout += c;
    });
    child.stderr.on("data", (c: Buffer) => {
      stderr += c;
    });
    child.on("error", (e) => {
      clearTimeout(timer);
      reject(e);
    });
    child.on("close", (code) => {
      clearTimeout(timer);
      resolve({ code: code ?? 1, stdout, stderr });
    });
  });
}

export function parseCliJson(stdout: string): unknown {
  const obj = stdout.indexOf("{");
  const arr = stdout.indexOf("[");
  const start = obj < 0 ? arr : arr < 0 ? obj : Math.min(obj, arr);
  if (start < 0) throw new Error(`vidmuse 输出不含 JSON：${stdout.slice(0, 200)}`);
  return JSON.parse(stdout.slice(start));
}

export function extractUrls(value: unknown): string[] {
  if (typeof value === "string") return /^https?:\/\//.test(value) ? [value] : [];
  if (Array.isArray(value)) return value.flatMap(extractUrls);
  if (value && typeof value === "object") return Object.values(value).flatMap(extractUrls);
  return [];
}

export function extractTaskId(value: unknown): string | null {
  if (Array.isArray(value)) {
    for (const item of value) {
      const t = extractTaskId(item);
      if (t) return t;
    }
    return null;
  }
  if (value && typeof value === "object") {
    for (const [key, val] of Object.entries(value)) {
      if (/task|request|job/i.test(key) && typeof val === "string" && val) return val;
    }
    for (const val of Object.values(value)) {
      const t = extractTaskId(val);
      if (t) return t;
    }
  }
  return null;
}

export async function listModels(type: "image" | "video"): Promise<string[]> {
  const flag = type === "image" ? "--image" : "--video";
  const result = await runCli(["model", "list", flag, "--output", "json"], 60_000);
  const data = (parseCliJson(result.stdout) as { data?: Array<{ name?: string }> }).data ?? [];
  return data.map((m) => m.name).filter((n): n is string => Boolean(n));
}

export async function runModelSync(param: object, timeoutMs = 600_000): Promise<{ urls: string[]; raw: unknown }> {
  const result = await runCli(["model", "run", "--output", "json", "--param", JSON.stringify(param)], timeoutMs);
  if (result.code !== 0) throw new Error(`vidmuse model run 失败(${result.code})：${result.stderr.slice(0, 500)}`);
  const raw = parseCliJson(result.stdout);
  const urls = extractUrls(raw);
  if (!urls.length) throw new Error("vidmuse model run 结果中未找到媒体 URL");
  return { urls, raw };
}

export async function submitAsync(param: object): Promise<string> {
  const result = await runCli(["model", "run", "--async", "--output", "json", "--param", JSON.stringify(param)], 120_000);
  if (result.code !== 0) throw new Error(`vidmuse 提交失败(${result.code})：${result.stderr.slice(0, 500)}`);
  let taskId: string | null = null;
  try {
    taskId = extractTaskId(parseCliJson(result.stdout));
  } catch {
    // 输出可能不是 JSON，走纯文本兜底
  }
  if (!taskId) {
    const lines = result.stdout.trim().split(/\r?\n/).filter(Boolean);
    const last = lines[lines.length - 1] ?? "";
    if (/^[A-Za-z0-9_-]{6,}$/.test(last)) taskId = last;
  }
  if (!taskId) throw new Error(`无法从 vidmuse 输出提取任务 ID：${result.stdout.slice(0, 300)}`);
  return taskId;
}

/** 深走结果找明确的失败信号（error/fail 键或内容），避免把"进行中"误判为失败。 */
export function findFailureSignal(value: unknown): string | null {
  if (typeof value === "string") return /fail|error/i.test(value) ? value : null;
  if (Array.isArray(value)) {
    for (const item of value) {
      const f = findFailureSignal(item);
      if (f) return f;
    }
    return null;
  }
  if (value && typeof value === "object") {
    for (const [key, val] of Object.entries(value)) {
      if (/fail|error/i.test(key) && val !== null) return typeof val === "string" ? val : key;
      const f = findFailureSignal(val);
      if (f) return f;
    }
  }
  return null;
}

export async function queryResult(taskId: string): Promise<{ state: "completed" | "pending" | "failed"; urls: string[]; raw: unknown }> {
  const result = await runCli(["model", "result", taskId, "--output", "json"], 60_000);
  let raw: unknown = null;
  try {
    raw = parseCliJson(result.stdout);
  } catch {
    raw = null;
  }
  const urls = raw ? extractUrls(raw) : [];
  if (urls.length) return { state: "completed", urls, raw };
  // 无 URL：有明确失败信号才判失败，否则（进行中/网络抖动）保持 pending 让平台继续轮询
  const failure = findFailureSignal(raw);
  if (failure) return { state: "failed", urls, raw };
  return { state: "pending", urls, raw };
}
