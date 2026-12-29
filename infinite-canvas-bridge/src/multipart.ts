import Busboy from "busboy";
import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import type { IncomingMessage } from "node:http";

export type ParsedFile = { field: string; filename: string; path: string };
export type ParsedForm = { fields: Record<string, string>; files: ParsedFile[]; dir: string };

export function parseMultipart(req: IncomingMessage): Promise<ParsedForm> {
  return new Promise((resolve, reject) => {
    const bb = Busboy({ headers: req.headers as Record<string, string> });
    const fields: Record<string, string> = {};
    const pending: Array<{ field: string; filename: string; chunks: Buffer[] }> = [];
    bb.on("field", (name, val) => {
      fields[name] = val;
    });
    bb.on("file", (name, stream, info) => {
      const chunks: Buffer[] = [];
      stream.on("data", (c: Buffer) => chunks.push(c));
      stream.on("end", () => pending.push({ field: name, filename: info.filename || "file", chunks }));
    });
    bb.on("error", reject);
    bb.on("close", () => {
      void (async () => {
        const dir = await mkdtemp(path.join(tmpdir(), "vidmuse-bridge-"));
        const files: ParsedFile[] = [];
        for (const [i, item] of pending.entries()) {
          const safe = item.filename.replace(/[^\w.-]/g, "_");
          const p = path.join(dir, `${i}-${safe}`);
          await writeFile(p, Buffer.concat(item.chunks));
          files.push({ field: item.field, filename: item.filename, path: p });
        }
        resolve({ fields, files, dir });
      })().catch(reject);
    });
    req.pipe(bb);
  });
}
