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

// Python: a dedicated worker that loads Pyodide (Python compiled to
// WebAssembly) from our own origin (web/public/pyodide/, fetched once at
// build time by scripts/fetch_pyodide.sh — never a third-party CDN) and
// stays alive across runs, so only the first run in a page pays the load.
// PY_TIMEOUT_MS is generous because that first load is part of it.
const PY_TIMEOUT_MS = 20000;
const PY_LOAD_ERROR = "הדפדפן הזה לא תומך בהרצה כאן";

let pythonWorker = null;
let nextPyId = 1;

/** Tests only: forget the persistent worker so the next call starts fresh,
 *  instead of reusing whatever a previous test left running. */
export function _resetPythonWorkerForTests() {
  pythonWorker = null;
}

function getPythonWorker() {
  if (!pythonWorker) pythonWorker = new Worker("/pyWorker.js");
  return pythonWorker;
}

export function runPython(code) {
  return new Promise((resolve) => {
    let worker;
    try {
      worker = getPythonWorker();
    } catch {
      resolve({ ok: false, lines: [], error: PY_LOAD_ERROR });
      return;
    }
    const id = nextPyId++;
    let settled = false;
    const finish = (result, kill) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      worker.removeEventListener("message", onMessage);
      if (kill) {
        worker.terminate();
        if (pythonWorker === worker) pythonWorker = null; // reloaded fresh next time
      }
      resolve(result);
    };
    const timer = setTimeout(
      () => finish({ ok: false, lines: [], timedOut: true, error: "הריצה ארכה יותר מדי זמן ונעצרה (לולאה אינסופית?)" }, true),
      PY_TIMEOUT_MS,
    );
    function onMessage(e) {
      if (e.data.id !== id) return; // some other call's answer
      finish(e.data, false);
    }
    worker.addEventListener("message", onMessage);
    // The worker could not even start (its files are missing or blocked): say so, instead of a bare browser error.
    worker.onerror = (e) => finish(
      { ok: false, lines: [], error: `לא הצלחתי לטעון את סביבת Python. ${e.message || ""}`.trim() }, true);
    worker.postMessage({ id, code });
  });
}

const JS_NAMES = new Set(["javascript", "js"]);
const PY_NAMES = new Set(["python", "py"]);

export const canRun = (language) => {
  const l = (language || "").trim().toLowerCase();
  return JS_NAMES.has(l) || PY_NAMES.has(l);
};

/** First Python run in the page loads Pyodide, which takes a few seconds. */
export const loadsSlowly = (language) => PY_NAMES.has((language || "").trim().toLowerCase());

/** Runs `code` in whichever of the two runners matches `language`. */
export function runCode(language, code) {
  const l = (language || "").trim().toLowerCase();
  if (JS_NAMES.has(l)) return runJavaScript(code);
  if (PY_NAMES.has(l)) return runPython(code);
  return Promise.resolve({ ok: false, lines: [], error: "שפה לא נתמכת" });
}
