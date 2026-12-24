/** Reading the student's own files in the browser. Only plain text and
 *  Markdown: anything else would need a parser whose output nobody checked,
 *  and silently reading a PDF as garbage is worse than saying "not yet". */

export const MAX_FILES = 10;
export const MAX_FILE_BYTES = 200_000;
const OK = /\.(txt|md|markdown)$/i;

// The same rules as backend/upload_check.py, applied to the raw bytes so the
// answer is immediate. The server checks again: it is the one that counts.
const SIGNATURES = [
  ["%PDF-", "PDF"], ["PK\x03\x04", "ZIP (או מסמך Office)"], ["\x7fELF", "תוכנה"], ["MZ", "תוכנה"],
  ["\x89PNG", "תמונה"], ["GIF8", "תמונה"], ["\xff\xd8\xff", "תמונה"], ["\x1f\x8b", "קובץ דחוס"],
  ["\xd0\xcf\x11\xe0", "מסמך Office ישן"],
];
const MAX_BAD_RATIO = 0.02;

/** What is wrong with these bytes as a text file, or null. */
export function problemWithBytes(bytes) {
  const head = String.fromCharCode(...bytes.slice(0, 8));
  for (const [sig, kind] of SIGNATURES) if (head.startsWith(sig)) return `זה קובץ ${kind}, לא טקסט`;
  if (bytes.includes(0)) return "הקובץ מכיל תווים בינאריים";
  const text = new TextDecoder("utf-8").decode(bytes);
  let bad = 0;
  for (const c of text) if (c === "\ufffd" || (c < " " && c !== "\n" && c !== "\r" && c !== "\t")) bad++;
  if (bad / Math.max(text.length, 1) > MAX_BAD_RATIO) return "התוכן לא נקרא כטקסט תקין (קידוד לא מוכר, או קובץ שאינו טקסט)";
  return null;
}

export async function readTextFiles(fileList, alreadyHave = 0) {
  const files = [];
  const problems = [];
  for (const f of Array.from(fileList || [])) {
    if (alreadyHave + files.length >= MAX_FILES) {
      problems.push(`אפשר להעלות עד ${MAX_FILES} קבצים`);
      break;
    }
    if (!OK.test(f.name)) { problems.push(`${f.name}: רק קבצי טקסט או Markdown נתמכים כרגע`); continue; }
    if (f.size > MAX_FILE_BYTES) { problems.push(`${f.name}: גדול מדי (עד 200KB)`); continue; }
    const bytes = new Uint8Array(await f.arrayBuffer());
    const wrong = problemWithBytes(bytes);
    if (wrong) { problems.push(`${f.name}: ${wrong}`); continue; }
    const text = new TextDecoder("utf-8").decode(bytes).trim();
    if (!text) { problems.push(`${f.name}: הקובץ ריק`); continue; }
    files.push({ title: f.name.replace(/\.[^.]+$/, ""), text });
  }
  return { files, problems };
}
