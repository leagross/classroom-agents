/* A dedicated worker for running a student's Python, kept alive across runs
 * so only the first one pays for loading Pyodide. Served from our own
 * origin (web/public/pyodide/, fetched once at build time by
 * scripts/fetch_pyodide.sh) — the student's browser never talks to a CDN.
 * See web/src/lib/codeRunner.js for the main-thread side. */
importScripts("/pyodide/pyodide.js");

const ready = loadPyodide({ indexURL: "/pyodide/" });
let locked = false;

self.onmessage = async (e) => {
  const { id, code } = e.data;
  try {
    const pyodide = await ready;
    // Loading Pyodide itself needs same-origin fetches (for its own wasm and
    // stdlib); only once that is done do we shut off everything else.
    if (!locked) {
      locked = true;
      self.XMLHttpRequest = self.WebSocket = self.Worker = undefined;
      const realFetch = self.fetch;
      self.fetch = (url, opts) => {
        const target = new URL(url, self.location.href);
        if (target.origin !== self.location.origin) return Promise.reject(new Error("blocked"));
        return realFetch(url, opts);
      };
    }
    pyodide.runPython("import sys, io\nsys.stdout = sys.stderr = io.StringIO()");
    let ok = true;
    let error = null;
    try {
      await pyodide.runPythonAsync(code);
    } catch (err) {
      ok = false;
      const text = (err && err.message) || String(err);
      // Pyodide's error is a full Python traceback; the last line is the
      // actual exception, which is what a student needs to see first.
      error = text.trim().split("\n").filter(Boolean).pop() || text;
    }
    const output = pyodide.runPython("sys.stdout.getvalue()");
    const lines = output ? output.replace(/\n+$/, "").split("\n").map((text) => ({ kind: "log", text })) : [];
    self.postMessage({ id, ok, lines, error });
  } catch (err) {
    self.postMessage({
      id, ok: false, lines: [],
      error: "לא הצלחתי לטעון את סביבת Python: " + ((err && err.message) || String(err)),
    });
  }
};
