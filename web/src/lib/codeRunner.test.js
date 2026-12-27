import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { canRun, runJavaScript } from "./codeRunner";

describe("canRun", () => {
  it("knows only javascript, case-insensitively, and nothing else", () => {
    expect(canRun("javascript")).toBe(true);
    expect(canRun("JS")).toBe(true);
    expect(canRun("python")).toBe(false);
    expect(canRun(null)).toBe(false);
    expect(canRun(undefined)).toBe(false);
  });
});

describe("runJavaScript", () => {
  let instances;

  beforeEach(() => {
    instances = [];
    vi.stubGlobal("URL", { ...URL, createObjectURL: vi.fn(() => "blob:fake") });
    vi.stubGlobal(
      "Worker",
      class {
        constructor() {
          instances.push(this);
        }
        postMessage(code) {
          this.lastCode = code;
        }
        terminate() {
          this.terminated = true;
        }
      },
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("resolves with whatever the worker posts back, then terminates it", async () => {
    const promise = runJavaScript("console.log(1)");
    const worker = instances[0];
    expect(worker.lastCode).toBe("console.log(1)");
    worker.onmessage({ data: { ok: true, lines: [{ kind: "log", text: "1" }] } });
    expect(await promise).toEqual({ ok: true, lines: [{ kind: "log", text: "1" }] });
    expect(worker.terminated).toBe(true);
  });

  it("times out and terminates a hung worker instead of waiting forever", async () => {
    vi.useFakeTimers();
    const promise = runJavaScript("while (true) {}");
    vi.advanceTimersByTime(3001);
    const result = await promise;
    expect(result.timedOut).toBe(true);
    expect(instances[0].terminated).toBe(true);
  });

  it("ignores a late message after the timeout already resolved it", async () => {
    vi.useFakeTimers();
    const promise = runJavaScript("while (true) {}");
    vi.advanceTimersByTime(3001);
    const result = await promise;
    instances[0].onmessage({ data: { ok: true, lines: [] } }); // arrives too late
    expect(result.timedOut).toBe(true); // the already-resolved value is unchanged
  });

  it("fails cleanly, without throwing, when the browser has no Worker support", async () => {
    vi.unstubAllGlobals();
    vi.stubGlobal("URL", { ...URL, createObjectURL: vi.fn(() => "blob:fake") });
    const result = await runJavaScript("1");
    expect(result.ok).toBe(false);
    expect(result.error).toBeTruthy();
  });
});
