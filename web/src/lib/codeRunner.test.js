import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { _resetPythonWorkerForTests, canRun, loadsSlowly, runCode, runJavaScript, runPython } from "./codeRunner";

describe("canRun", () => {
  it("knows javascript and python, case-insensitively, and nothing else", () => {
    expect(canRun("javascript")).toBe(true);
    expect(canRun("JS")).toBe(true);
    expect(canRun("python")).toBe(true);
    expect(canRun("Py")).toBe(true);
    expect(canRun("java")).toBe(false);
    expect(canRun(null)).toBe(false);
    expect(canRun(undefined)).toBe(false);
  });
});

describe("loadsSlowly", () => {
  it("is true only for python, the one that loads a runtime first", () => {
    expect(loadsSlowly("python")).toBe(true);
    expect(loadsSlowly("javascript")).toBe(false);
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

/** The python worker is persistent (findable by id-tagged messages), unlike
 *  the one-off worker used for JavaScript, so the fake needs event listeners
 *  and id-aware messages instead of a single onmessage callback. */
class FakePythonWorker {
  constructor() {
    this.listeners = {};
    this.terminated = false;
  }
  addEventListener(type, fn) {
    (this.listeners[type] ||= []).push(fn);
  }
  removeEventListener(type, fn) {
    this.listeners[type] = (this.listeners[type] || []).filter((f) => f !== fn);
  }
  postMessage(data) {
    this.lastMessage = data;
  }
  terminate() {
    this.terminated = true;
  }
  emit(type, data) {
    (this.listeners[type] || []).forEach((fn) => fn(data));
  }
}

describe("runPython", () => {
  let instances;

  beforeEach(() => {
    instances = [];
    _resetPythonWorkerForTests(); // otherwise a previous test's worker would be reused
    vi.stubGlobal(
      "Worker",
      class extends FakePythonWorker {
        constructor() {
          super();
          instances.push(this);
        }
      },
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("resolves with the matching reply and keeps the worker alive for the next run", async () => {
    const promise = runPython("print(1)");
    const worker = instances[0];
    const { id } = worker.lastMessage;
    worker.emit("message", { data: { id, ok: true, lines: [{ kind: "log", text: "1" }] } });
    expect(await promise).toEqual({ id, ok: true, lines: [{ kind: "log", text: "1" }] });
    expect(worker.terminated).toBe(false);

    // A second call reuses the same worker — no second Worker is created.
    const second = runPython("print(2)");
    worker.emit("message", { data: { id: worker.lastMessage.id, ok: true, lines: [] } });
    await second;
    expect(instances).toHaveLength(1);
  });

  it("ignores a reply meant for a different call", async () => {
    const promise = runPython("print(1)");
    const worker = instances[0];
    worker.emit("message", { data: { id: worker.lastMessage.id + 999, ok: true, lines: [] } });
    worker.emit("message", { data: { id: worker.lastMessage.id, ok: true, lines: [{ kind: "log", text: "real" }] } });
    expect((await promise).lines[0].text).toBe("real");
  });

  it("times out, terminates the worker, and loads a fresh one next time", async () => {
    vi.useFakeTimers();
    const promise = runPython("while True: pass");
    vi.advanceTimersByTime(20001);
    const result = await promise;
    expect(result.timedOut).toBe(true);
    expect(instances[0].terminated).toBe(true);

    const second = runPython("print(1)");
    instances[1].emit("message", { data: { id: instances[1].lastMessage.id, ok: true, lines: [] } });
    await second;
    expect(instances).toHaveLength(2); // the hung worker was replaced, not reused
  });
});

describe("runPython when the worker cannot start", () => {
  it("explains that Python could not be loaded, drops the worker, and tries a fresh one next time", async () => {
    _resetPythonWorkerForTests();
    const created = [];
    vi.stubGlobal("Worker", class extends FakePythonWorker {
      constructor() {
        super();
        created.push(this);
      }
    });
    const promise = runPython("print(1)");
    created[0].onerror({ message: "importScripts failed" });
    const result = await promise;
    expect(result.ok).toBe(false);
    expect(result.error).toContain("לא הצלחתי לטעון את סביבת Python");
    expect(created[0].terminated).toBe(true);

    runPython("print(2)");
    expect(created).toHaveLength(2);
    vi.unstubAllGlobals();
  });
});

describe("runCode", () => {
  it("routes to the matching runner and refuses an unsupported language without touching Worker", async () => {
    vi.stubGlobal("Worker", class { constructor() { throw new Error("must not be constructed"); } });
    const result = await runCode("java", "class X {}");
    expect(result).toEqual({ ok: false, lines: [], error: "שפה לא נתמכת" });
    vi.unstubAllGlobals();
  });
});
