import { describe, expect, it } from "vitest";
import { extractTaskId, extractUrls, findFailureSignal, parseCliJson } from "./vidmuse.js";

describe("parseCliJson", () => {
  it("容忍 JSON 前缀日志", () => {
    const parsed = parseCliJson('INFO some log\n{"data":[{"name":"m"}]}\n');
    expect(parsed).toEqual({ data: [{ name: "m" }] });
  });
  it("无 JSON 时抛错", () => {
    expect(() => parseCliJson("no json here")).toThrow();
  });
});

describe("extractUrls", () => {
  it("深走嵌套结构收集 URL", () => {
    const urls = extractUrls({ a: { videos: [{ url: "https://cdn/x.mp4" }] }, b: ["https://cdn/y.png", "not-url"] });
    expect(urls).toEqual(["https://cdn/x.mp4", "https://cdn/y.png"]);
  });
  it("非 http 字符串与原始类型跳过", () => {
    expect(extractUrls({ a: 1, b: "ftp://x", c: null })).toEqual([]);
  });
});

describe("extractTaskId", () => {
  it("从嵌套对象提取 taskId", () => {
    expect(extractTaskId({ data: { task_id: "abc-123" } })).toBe("abc-123");
    expect(extractTaskId({ requestId: "req_9" })).toBe("req_9");
  });
  it("找不到返回 null", () => {
    expect(extractTaskId({ foo: "bar" })).toBeNull();
  });
  it("不含任务键的普通字符串不误判", () => {
    expect(extractTaskId({ name: "bytedance/seedream/v5/pro" })).toBeNull();
  });
});

describe("parseCliJson 数组输出", () => {
  it("解析以数组开头的输出", () => {
    expect(parseCliJson('log\n["https://x/y.png"]\n')).toEqual(["https://x/y.png"]);
  });
});

describe("findFailureSignal", () => {
  it("error 键识别为失败", () => {
    expect(findFailureSignal({ error: { message: "bad" } })).toBeTruthy();
    expect(findFailureSignal({ error: "boom" })).toBe("boom");
  });
  it("URL 数组不误判为失败", () => {
    expect(findFailureSignal(["https://cdn/v.mp4"])).toBeNull();
  });
});
