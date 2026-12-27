/** Runs a student's JavaScript in the browser: a sandboxed Web Worker with no
 *  network, no DOM and nothing persisted, stopped after a time limit if it
 *  hangs. This is a convenience for the student to try their own code before
 *  submitting — the teacher's check still only reads the text, exactly as
 *  before; nothing here changes how a submission is graded, and nothing
 *  here ever leaves the browser. */

const TIMEOUT_MS = 3000;
const MAX_LINES = 500;
const MAX_OUTPUT_CHARS = 20000;

// Everything below runs inside the worker's own global scope — already
// isolated from the page (no DOM, no cookies, no localStorage) — with the
// few remaining ways out switched off too.
const WORKER_BODY = `
self.fetch = self.XMLHttpRequest = self.WebSocket = self.Worker = undefined;
self.importScripts = () => { throw new Error("blocked"); };
self.caches = self.indexedDB = undefined;

const lines = [];
let chars = 0;
function capture(kind, args) {
  if (lines.length >= ${MAX_LINES} || chars > ${MAX_OUTPUT_CHARS}) return;
  const text = args.map((a) => {
    if (typeof a === "string") return a;
    try { return JSON.stringify(a); } catch { return String(a); }
  }).join(" ");
  chars += text.length;
  lines.push({ kind, text });
}
console.log = console.info = (...a) => capture("log", a);
console.warn = (...a) => capture("warn", a);
console.error = (...a) => capture("error", a);

self.onmessage = (e) => {
  try {
    new Function(e.data)();
    self.postMessage({ ok: true, lines, truncated: lines.length >= ${MAX_LINES} || chars > ${MAX_OUTPUT_CHARS} });
  } catch (err) {
    self.postMessage({ ok: false, lines, error: (err && err.message) || String(err) });
  }
};
`;

let workerUrl = null;

function getWorkerUrl() {
  if (!workerUrl) workerUrl = URL.createObjectURL(new Blob([WORKER_BODY], { type: "text/javascript" }));
  return workerUrl;
}

/** Runs `code`, resolving with { ok, lines: [{kind, text}], error?, timedOut?, truncated? }. */
export function runJavaScript(code) {
  return new Promise((resolve) => {
    let worker;
    try {
      worker = new Worker(getWorkerUrl());
    } catch {
      resolve({ ok: false, lines: [], error: "הדפדפן הזה לא תומך בהרצה כאן" });
      return;
    }
    let settled = false;
    const finish = (result) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      worker.terminate();
      resolve(result);
    };
    const timer = setTimeout(
      () => finish({ ok: false, lines: [], timedOut: true, error: "הריצה ארכה יותר מדי זמן ונעצרה (לולאה אינסופית?)" }),
      TIMEOUT_MS,
    );
    worker.onmessage = (e) => finish(e.data);
    worker.onerror = (e) => finish({ ok: false, lines: [], error: e.message || "שגיאה בהרצה" });
    worker.postMessage(code);
  });
}

// Only JavaScript runs in the browser today; other languages still go
// straight to the AI check, exactly as before.
const RUNNABLE = new Set(["javascript", "js"]);

export const canRun = (language) => RUNNABLE.has((language || "").trim().toLowerCase());
