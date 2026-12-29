import { describe, expect, it } from "vitest";
import { ALLOWED_ORIGINS } from "./config.js";
import { applyCors, sendJson } from "./httputil.js";

function mockRes() {
  return {
    headers: {} as Record<string, string>,
    status: 0,
    body: null as unknown,
    setHeader(k: string, v: string) {
      this.headers[k] = v;
    },
    writeHead(s: number, h: Record<string, string>) {
      this.status = s;
      Object.assign(this.headers, h);
      return this as never;
    },
    end(b?: string) {
      this.body = b;
    },
  };
}

describe("applyCors", () => {
  it("白名单 origin 放行并写 CORS 头", () => {
    const res = mockRes();
    const ok = applyCors({ headers: { origin: "https://canvas.best" } } as never, res as never);
    expect(ok).toBe(true);
    expect(res.headers["Access-Control-Allow-Origin"]).toBe("https://canvas.best");
  });
  it("白名单外 origin 拒绝", () => {
    const res = mockRes();
    expect(applyCors({ headers: { origin: "https://evil.example" } } as never, res as never)).toBe(false);
  });
  it("无 origin（curl 直调）放行", () => {
    const res = mockRes();
    expect(applyCors({ headers: {} } as never, res as never)).toBe(true);
  });
  it("预检请求返回允许的方法与头", () => {
    const res = mockRes();
    applyCors({ headers: { origin: ALLOWED_ORIGINS[0] }, method: "OPTIONS" } as never, res as never);
    expect(res.headers["Access-Control-Allow-Methods"]).toContain("POST");
    expect(res.headers["Access-Control-Allow-Headers"]).toContain("Authorization");
  });
});

describe("sendJson", () => {
  it("写状态码与 JSON body", () => {
    const res = mockRes();
    sendJson(res as never, 200, { ok: true });
    expect(res.status).toBe(200);
    expect(JSON.parse(res.body as string)).toEqual({ ok: true });
    expect(res.headers["Content-Type"]).toBe("application/json");
  });
});
