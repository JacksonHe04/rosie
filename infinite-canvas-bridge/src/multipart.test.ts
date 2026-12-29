import { describe, expect, it } from "vitest";
import { Readable } from "node:stream";
import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { parseMultipart } from "./multipart.js";

function multipartRequest(): Readable & { headers: Record<string, string> } {
  const boundary = "----bridge-test";
  const body = Buffer.from(
    [
      `--${boundary}`,
      'Content-Disposition: form-data; name="model"',
      "",
      "bytedance/seedream/v5/pro",
      `--${boundary}`,
      'Content-Disposition: form-data; name="prompt"',
      "",
      "a cat",
      `--${boundary}`,
      'Content-Disposition: form-data; name="image"; filename="ref.png"',
      "Content-Type: image/png",
      "",
      "",
    ].join("\r\n") +
      "PNGDATA" +
      `\r\n--${boundary}--\r\n`,
  );
  const s = new Readable({ read() {} }) as Readable & { headers: Record<string, string> };
  s.headers = { "content-type": `multipart/form-data; boundary=${boundary}` };
  process.nextTick(() => {
    s.push(body);
    s.push(null);
  });
  return s;
}

describe("parseMultipart", () => {
  it("解析字段与文件，文件写入临时目录", async () => {
    const req = multipartRequest();
    const { fields, files, dir } = await parseMultipart(req as never);
    expect(fields.model).toBe("bytedance/seedream/v5/pro");
    expect(fields.prompt).toBe("a cat");
    expect(files).toHaveLength(1);
    expect(files[0].field).toBe("image");
    expect(files[0].filename).toBe("ref.png");
    expect(existsSync(files[0].path)).toBe(true);
    expect(await readFile(files[0].path, "utf8")).toBe("PNGDATA");
    expect(dir).toContain("vidmuse-bridge");
  });
});
