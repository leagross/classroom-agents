import { afterEach, describe, expect, it, vi } from "vitest";
import { authHeaders, streamSSE } from "./client";

const bodyOf = (chunks) => {
  const enc = new TextEncoder();
  let i = 0;
  return { getReader: () => ({ read: async () => (i < chunks.length ? { value: enc.encode(chunks[i++]), done: false } : { done: true }) }) };
};
afterEach(() => vi.unstubAllGlobals());

describe("streamSSE: the wire format the server's orchestrator produces", () => {
  it("parses events even when a chunk boundary splits one in two", async () => {
    const wire = ['data: {"type":"start","name":"א"}\n\ndata: {"type":"to', 'ken","text":"ב"}\n\n', 'data: {"type":"done"}\n\n'];
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, body: bodyOf(wire) })));
    const events = [];
    await streamSSE("/api/x", { a: 1 }, (e) => events.push(e), "נכשל");
    expect(events).toEqual([{ type: "start", name: "א" }, { type: "token", text: "ב" }, { type: "done" }]);
  });

  it("skips malformed or non-data lines instead of dying", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, body: bodyOf([": keep-alive\n\ndata: {oops\n\ndata: {\"type\":\"done\"}\n\n"]) })));
    const events = [];
    await streamSSE("/api/x", {}, (e) => events.push(e), "נכשל");
    expect(events).toEqual([{ type: "done" }]);
  });

  it("turns an HTTP failure into one error event with the generic text", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: false, body: null })));
    const events = [];
    await streamSSE("/api/x", {}, (e) => events.push(e), "השרת נכשל");
    expect(events).toEqual([{ type: "error", detail: "השרת נכשל" }]);
  });

  it("posts JSON with the user's key in the header", async () => {
    localStorage.setItem("classroom_anthropic_api_key", "sk-ant-abc");
    const fetchMock = vi.fn(async () => ({ ok: true, body: bodyOf([]) }));
    vi.stubGlobal("fetch", fetchMock);
    await streamSSE("/api/m", { q: 1 }, () => {}, "x");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/m");
    expect(init.method).toBe("POST");
    expect(init.headers["X-Anthropic-Key"]).toBe("sk-ant-abc");
    expect(JSON.parse(init.body)).toEqual({ q: 1 });
  });
});

describe("authHeaders", () => {
  it("sends no key header when none is stored", () => {
    expect(authHeaders()).toEqual({ "Content-Type": "application/json" });
  });
});
