/** Finding a ready course for a goal, in the browser: no model call, no cost,
 *  nothing to download. It knows Hebrew word forms, small typos and the names
 *  listed in catalogTerms.js; it does not understand sentences. */

import { SUBJECTS } from "./catalogTerms";

const FINALS = { "ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ" };

/** Lower case, no vowel points or geresh, final letters as regular ones, single spaces. */
const normalize = (text) =>
  (text || "")
    .toLowerCase()
    .replace(/[\u0591-\u05C7'’׳]/g, "")
    .replace(/[ךםןףץ]/g, (c) => FINALS[c])
    .split(/[^\p{L}\p{N}+#]+/u)
    .filter(Boolean)
    .join(" ");

/** The forms a word may stand for: as written, without attached prefixes
 *  (ו, ה, ב, ל, מ, ש, כ) and without a plural or feminine ending. */
function forms(word) {
  const out = new Set([word]);
  let rest = word;
  for (let i = 0; i < 2 && rest.length > 3 && "והבלמשכ".includes(rest[0]); i++) {
    rest = rest.slice(1);
    out.add(rest);
  }
  for (const f of [...out]) {
    const single = f.replace(/(ימ|ות|ה|s)$/, "");
    if (single !== f && single.length >= 3) out.add(single);
  }
  return [...out];
}

const FILLER = new Set(
  ["להבין", "ללמוד", "לימוד", "להיות", "להפוך", "מאפס", "רוצה", "אני", "את", "של", "על", "עם", "איך", "קורס",
    "מתחילים", "מתקדמים", "מבוא", "יסודות", "מקצועי", "בסיס"].map(normalize),
);

/** One pattern per subject; a name may carry prefixes, and so may its second word. */
const PATTERNS = SUBJECTS.map((names) => {
  const alternatives = names.map((n) => normalize(n).split(" ").join(" [ה]?")).join("|");
  return new RegExp(`(?<= )[והבלמשכ]{0,2}(?:${alternatives})(?:ימ|ות)?(?= )`, "gu");
});

/** What a text is about: the subjects it names, and its other words. */
function read(text) {
  let rest = ` ${normalize(text)} `;
  const subjects = new Set();
  PATTERNS.forEach((pattern, i) => {
    rest = rest.replace(pattern, () => {
      subjects.add(i);
      return "";
    });
  });
  const words = rest.split(" ").filter((w) => w.length >= 2 && !forms(w).some((f) => FILLER.has(f)));
  return { subjects, words };
}

/** At most one letter added, dropped or changed. */
function close(a, b) {
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  while (i < a.length && a[i] === b[i]) i++;
  const skipA = a.length >= b.length ? 1 : 0;
  const skipB = b.length >= a.length ? 1 : 0;
  return a.slice(i + skipA) === b.slice(i + skipB);
}

const sameWord = (a, b) =>
  forms(a).some((x) => forms(b).some((y) => x === y || (x.length >= 5 && y.length >= 5 && close(x, y))));

/** Courses sharing at least half of the query's subjects and words, best first.
 *  An empty query matches everything. */
export function searchCatalog(courses, query) {
  const wanted = read(query);
  const size = wanted.subjects.size + wanted.words.length;
  if (!size) return courses;
  return courses
    .map((c) => {
      const has = read([c.title, ...c.courses.flatMap((k) => [k.title, ...k.units])].join(" . "));
      const hits =
        [...wanted.subjects].filter((s) => has.subjects.has(s)).length +
        wanted.words.filter((w) => has.words.some((h) => sameWord(w, h))).length;
      return { c, hits };
    })
    .filter(({ hits }) => hits * 2 >= size)
    .sort((a, b) => b.hits - a.hits)
    .map(({ c }) => c);
}
