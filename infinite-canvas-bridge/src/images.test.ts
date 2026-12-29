import { describe, expect, it } from "vitest";
import { buildImageParam } from "./images.js";

describe("buildImageParam", () => {
  it("无参考图时只有 prompt", () => {
    expect(buildImageParam("m1", "hello", [])).toEqual({ model_name: "m1", prompt: "hello" });
  });
  it("有参考图时带 image_urls（本地路径，CLI 自动上传）", () => {
    const p = buildImageParam("m1", "hello", ["/tmp/a.png", "/tmp/b.png"]);
    expect(p).toEqual({ model_name: "m1", prompt: "hello", image_urls: ["/tmp/a.png", "/tmp/b.png"] });
  });
});
