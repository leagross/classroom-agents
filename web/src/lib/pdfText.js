/** The text of a PDF, read in the browser. pdf.js is large, so it is loaded
 *  only when a PDF is actually chosen. Only a PDF with a text layer works: a
 *  scan is a picture, and reading it would need OCR. */

const MAX_PAGES = 400;

export class PdfError extends Error {}

/** Lines of text in reading order as pdf.js reports them, pages separated by a blank line. */
export async function extractPdfText(bytes, maxChars) {
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
  const task = pdfjs.getDocument({ data: bytes.slice() }); // the worker takes the buffer it is given
  try {
    let doc;
    try {
      doc = await task.promise;
    } catch (e) {
      throw new PdfError(e?.name === "PasswordException" ? "ה-PDF מוגן בסיסמה" : "לא הצלחתי לפתוח את ה-PDF (אולי הוא פגום)");
    }
    const pages = [];
    let chars = 0;
    for (let n = 1; n <= Math.min(doc.numPages, MAX_PAGES) && chars <= maxChars; n++) {
      const content = await (await doc.getPage(n)).getTextContent();
      const text = content.items.map((i) => (i.str ?? "") + (i.hasEOL ? "\n" : "")).join("");
      pages.push(text.trim());
      chars += text.length;
    }
    return pages.filter(Boolean).join("\n\n");
  } finally {
    await task.destroy?.(); // frees the worker's copy of the file
  }
}
