/** Finding a ready course for a goal, in the browser: no model call, no cost. */

const FILLER = new Set(["להבין", "ללמוד", "להיות", "להפוך", "מאפס", "רוצה", "אני", "את", "של", "על", "עם", "איך", "קורס"]);

const words = (text) =>
  (text || "").toLowerCase().split(/[^\p{L}\p{N}+#]+/u).filter((w) => w.length >= 2 && !FILLER.has(w));

/** Courses sharing at least half of the query's words, best first. An empty
 *  query matches everything. Hebrew prefixes are covered by substring match. */
export function searchCatalog(courses, query) {
  const wanted = words(query);
  if (!wanted.length) return courses;
  return courses
    .map((c) => {
      const text = [c.title, ...c.courses.flatMap((k) => [k.title, ...k.units])].join(" ").toLowerCase();
      return { c, hits: wanted.filter((w) => text.includes(w)).length };
    })
    .filter(({ hits }) => hits * 2 >= wanted.length)
    .sort((a, b) => b.hits - a.hits)
    .map(({ c }) => c);
}
