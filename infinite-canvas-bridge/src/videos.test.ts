import { describe, expect, it } from "vitest";
import type { ParsedFile } from "./multipart.js";
import { buildVideoParam } from "./videos.js";

const file = (field: string, path: string): ParsedFile => ({ field, filename: "x", path });

describe("buildVideoParam", () => {
  it("frames 模式：first/last frame 进 image_urls", () => {
    const p = buildVideoParam(
      { model: "seedance-2.5/frame_to_video", prompt: "动起来", mode: "frames", seconds: "5", generate_audio: "false" },
      [file("first_frame", "/tmp/first.png"), file("last_frame", "/tmp/last.png")],
    );
    expect(p).toEqual({
      model_name: "seedance-2.5/frame_to_video",
      prompt: "动起来",
      image_urls: ["/tmp/first.png", "/tmp/last.png"],
      generation_type: "images_to_video",
      duration: 5,
      generate_audio: false,
    });
  });
  it("reference 模式：多图进 elements，参考视频单独 element", () => {
    const p = buildVideoParam(
      { model: "seedance-2.5", prompt: "参考这些图", mode: "reference" },
      [file("image[]", "/tmp/a.png"), file("image[]", "/tmp/b.png"), file("video[]", "/tmp/v.mp4")],
    );
    expect(p).toEqual({
      model_name: "seedance-2.5",
      prompt: "参考这些图",
      elements: [
        { reference_image_urls: ["/tmp/a.png", "/tmp/b.png"] },
        { video_url: "/tmp/v.mp4" },
      ],
      generation_type: "reference_to_video",
    });
  });
  it("audio 文件进 audios", () => {
    const p = buildVideoParam(
      { model: "m", prompt: "p", mode: "reference" },
      [file("audio[]", "/tmp/a.wav")],
    );
    expect(p).toMatchObject({ audios: [{ url: "/tmp/a.wav" }] });
  });
});

describe("buildVideoParam generation_type", () => {
  it("frames 单图 → image_to_video", () => {
    const p = buildVideoParam({ model: "m", prompt: "p", mode: "frames" }, [file("first_frame", "/tmp/f.png")]);
    expect(p).toMatchObject({ generation_type: "image_to_video" });
  });
  it("reference 带图 → reference_to_video，无图 → text_to_video", () => {
    const withRef = buildVideoParam({ model: "m", prompt: "p", mode: "reference" }, [file("image[]", "/tmp/a.png")]);
    const noRef = buildVideoParam({ model: "m", prompt: "p", mode: "reference" }, []);
    expect(withRef).toMatchObject({ generation_type: "reference_to_video" });
    expect(noRef).toMatchObject({ generation_type: "text_to_video" });
  });
});
