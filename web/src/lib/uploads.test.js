import { describe, expect, it } from "vitest";
import { problemWithBytes, readTextFiles } from "./uploads";

const bytes = (s) => Uint8Array.from(s, (c) => c.charCodeAt(0) & 255);
const file = (name, content) => {
  const data = typeof content === "string" ? new TextEncoder().encode(content) : content;
  return { name, size: data.length, arrayBuffer: async () => data.buffer.slice(data.byteOffset, data.byteOffset + data.length) };
};

describe("problemWithBytes", () => {
  it("accepts Hebrew, English and Markdown", () => {
    for (const t of ["שלום עולם\nשורה שנייה", "plain\r\ntext", "# Title\n\n- item"]) {
      expect(problemWithBytes(new TextEncoder().encode(t))).toBeNull();
    }
  });
  it("names known binary formats by their first bytes", () => {
    expect(problemWithBytes(bytes("%PDF-1.7 stuff"))).toContain("PDF");
    expect(problemWithBytes(bytes("PK\x03\x04zip"))).toContain("ZIP");
    expect(problemWithBytes(bytes("\x89PNG\r\n"))).toContain("תמונה");
  });
  it("refuses NUL bytes and mostly-garbage content", () => {
    expect(problemWithBytes(bytes("hello\x00world"))).toBeTruthy();
    expect(problemWithBytes(Uint8Array.from({ length: 200 }, (_, i) => 0x80 + (i % 40)))).toBeTruthy();
  });
});

describe("readTextFiles", () => {
  it("keeps a real .txt and refuses a PDF renamed .txt, saying which", async () => {
    const { files, problems } = await readTextFiles([file("a.txt", "תוכן אמיתי"), file("fake.txt", "%PDF-1.4 binary")]);
    expect(files).toEqual([{ title: "a", text: "תוכן אמיתי" }]);
    expect(problems).toEqual(["fake.txt: זה קובץ PDF, לא טקסט"]);
  });
});
