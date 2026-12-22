/** Reading the student's own files in the browser. Only plain text and
 *  Markdown: anything else would need a parser whose output nobody checked,
 *  and silently reading a PDF as garbage is worse than saying "not yet". */

export const MAX_FILES = 10;
export const MAX_FILE_BYTES = 200_000;
const OK = /\.(txt|md|markdown)$/i;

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
    const text = (await f.text()).trim();
    if (!text) { problems.push(`${f.name}: הקובץ ריק`); continue; }
    files.push({ title: f.name.replace(/\.[^.]+$/, ""), text });
  }
  return { files, problems };
}
