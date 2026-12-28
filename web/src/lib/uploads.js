/** Reading the student's own files in the browser: plain text, Markdown and PDF.
 *  Anything whose output could not be checked is refused with a reason: reading a
 *  scan or a reversed-Hebrew PDF as if it were text is worse than saying so. */

import { looksReversed } from "./hebrewOrder";

export const MAX_FILES = 10;
export const MAX_FILE_BYTES = 200_000;
export const MAX_PDF_BYTES = 10_000_000;
export const MAX_TEXT_CHARS = 200_000; // what the server keeps of a file
const TEXT_FILE = /\.(txt|md|markdown)$/i;
const PDF_FILE = /\.pdf$/i;

// The same rules as backend/upload_check.py, applied to the raw bytes so the
// answer is immediate. The server checks again: it is the one that counts.
const SIGNATURES = [
  ["%PDF-", "PDF"], ["PK\x03\x04", "ZIP (או מסמך Office)"], ["\x7fELF", "תוכנה"], ["MZ", "תוכנה"],
  ["\x89PNG", "תמונה"], ["GIF8", "תמונה"], ["\xff\xd8\xff", "תמונה"], ["\x1f\x8b", "קובץ דחוס"],
  ["\xd0\xcf\x11\xe0", "מסמך Office ישן"],
];
const MAX_BAD_RATIO = 0.02;

function badShare(text) {
  let bad = 0;
  for (const c of text) if (c === "\ufffd" || (c < " " && c !== "\n" && c !== "\r" && c !== "\t")) bad++;
  return bad / Math.max(text.length, 1);
}

function hebrewShare(text) {
  const letters = text.match(/\p{L}/gu) || [];
  const hebrew = text.match(/[\u05d0-\u05ea]/g) || [];
  return hebrew.length >= 20 ? hebrew.length / letters.length : 0;
}

/** { text } for bytes that are a text file, or { problem }. Older Hebrew files (Notepad's
 *  "ANSI", exports from old systems) are windows-1255, not UTF-8, and are read as that. */
export function decodeBytes(bytes) {
  const head = String.fromCharCode(...bytes.slice(0, 8));
  for (const [sig, kind] of SIGNATURES) if (head.startsWith(sig)) return { problem: `זה קובץ ${kind}, לא טקסט` };
  if (bytes.includes(0)) return { problem: "הקובץ מכיל תווים בינאריים" };
  const utf8 = new TextDecoder("utf-8").decode(bytes);
  if (badShare(utf8) <= MAX_BAD_RATIO) return { text: utf8 };
  const legacy = new TextDecoder("windows-1255").decode(bytes);
  if (badShare(legacy) <= MAX_BAD_RATIO && hebrewShare(legacy) >= 0.3) return { text: legacy };
  return { problem: "התוכן לא נקרא כטקסט תקין (קידוד לא מוכר, או קובץ שאינו טקסט)" };
}

/** What is wrong with these bytes as a text file, or null. */
export function problemWithBytes(bytes) {
  return decodeBytes(bytes).problem ?? null;
}

/** pdf.js hands back stray control characters now and then; the server counts them as noise. */
const tidy = (text) => text.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, " ").replace(/[ \t]+\n/g, "\n").trim();

async function readPdf(file) {
  if (file.size > MAX_PDF_BYTES) return { problem: "גדול מדי (עד 10MB)" };
  let raw;
  try {
    const { extractPdfText } = await import("./pdfText");
    raw = await extractPdfText(new Uint8Array(await file.arrayBuffer()), MAX_TEXT_CHARS);
  } catch (e) {
    return { problem: e?.message || "לא הצלחתי לקרוא את ה-PDF" };
  }
  const text = tidy(raw);
  if (!text) return { problem: "אין ב-PDF הזה טקסט שאפשר לקרוא. כנראה הוא סרוק כתמונה" };
  if (looksReversed(text)) {
    return { problem: "העברית ב-PDF הזה נשמרה בסדר הפוך, ולכן אי אפשר לקרוא אותו. אפשר להעתיק את הטקסט לקובץ טקסט ולהעלות אותו" };
  }
  return { text };
}

/** { files: [{title, text}], problems: [...], notes: [...] }: problems are files left out, notes are files kept with a caveat. */
export async function readUploads(fileList, alreadyHave = 0) {
  const files = [];
  const problems = [];
  const notes = [];
  for (const f of Array.from(fileList || [])) {
    if (alreadyHave + files.length >= MAX_FILES) {
      problems.push(`אפשר להעלות עד ${MAX_FILES} קבצים`);
      break;
    }
    let read;
    if (PDF_FILE.test(f.name)) {
      read = await readPdf(f);
    } else if (TEXT_FILE.test(f.name)) {
      if (f.size > MAX_FILE_BYTES) read = { problem: "גדול מדי (עד 200KB)" };
      else read = decodeBytes(new Uint8Array(await f.arrayBuffer()));
    } else {
      read = { problem: "נתמכים קבצי טקסט, Markdown ו-PDF" };
    }
    const text = read.text?.trim();
    if (read.problem || !text) { problems.push(`${f.name}: ${read.problem || "הקובץ ריק"}`); continue; }
    if (text.length > MAX_TEXT_CHARS) {
      notes.push(`${f.name}: נטענו ${MAX_TEXT_CHARS.toLocaleString()} התווים הראשונים מתוך ${text.length.toLocaleString()}`);
    }
    files.push({ title: f.name.replace(/\.[^.]+$/, ""), text: text.slice(0, MAX_TEXT_CHARS) });
  }
  return { files, problems, notes };
}
