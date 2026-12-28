import { describe, expect, it } from "vitest";
import { problemWithBytes, readUploads } from "./uploads";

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

describe("readUploads", () => {
  it("keeps a real .txt and refuses a PDF renamed .txt, saying which", async () => {
    const { files, problems } = await readUploads([file("a.txt", "תוכן אמיתי"), file("fake.txt", "%PDF-1.4 binary")]);
    expect(files).toEqual([{ title: "a", text: "תוכן אמיתי" }]);
    expect(problems).toEqual(["fake.txt: זה קובץ PDF, לא טקסט"]);
  });
});

/** windows-1255 has no encoder in the browser or Node: the Hebrew letters are 0xE0 + their place in the alphabet. */
const cp1255 = (text) =>
  Uint8Array.from([...text].map((c) => {
    const cp = c.codePointAt(0);
    return cp >= 0x05d0 && cp <= 0x05ea ? 0xe0 + cp - 0x05d0 : cp;
  }));

const HEBREW = "זהו קובץ טקסט בעברית שנשמר בקידוד ישן של חלונות. ".repeat(3);

describe("older Hebrew files (windows-1255)", () => {
  it("are read as Hebrew instead of being refused as unknown encoding", async () => {
    const { files, problems } = await readUploads([file("ישן.txt", cp1255(HEBREW))]);
    expect(problems).toEqual([]);
    expect(files[0].text).toBe(HEBREW.trim());
  });
  it("still refuse bytes that are not Hebrew in any encoding", () => {
    // Latin-1 French: é is 0xE9, which windows-1255 would turn into a Hebrew letter, but there are far too few of them.
    const latin1 = Uint8Array.from([..."Le café était très bon à Noël, et l'été était chaud. ".repeat(4)].map((c) => c.charCodeAt(0)));
    expect(problemWithBytes(latin1)).toBeTruthy();
  });
});

describe("what readUploads accepts", () => {
  it("says what is supported when the type is not", async () => {
    const { problems } = await readUploads([file("a.docx", "x")]);
    expect(problems).toEqual(["a.docx: נתמכים קבצי טקסט, Markdown ו-PDF"]);
  });
  it("refuses a text file over the byte limit, saying why", async () => {
    const { files, problems } = await readUploads([file("ארוך.md", "א".repeat(150_000))]);
    expect(files).toEqual([]);
    expect(problems).toEqual(["ארוך.md: גדול מדי (עד 200KB)"]);
  });
});
