/** Hebrew in a PDF is sometimes stored in visual order: every line comes out of
 *  the file reversed ("םולש" for "שלום"). Nothing can be taught from that, and
 *  reversing it back is a guess (numbers and English inside a line would be
 *  turned around too), so it is recognised and refused instead. A document is
 *  judged by a few very common words, found once forwards and once reversed. */

const COMMON = ["של", "את", "על", "עם", "הוא", "היא", "זה", "כל", "או", "גם", "אבל", "מה", "אם", "הם", "לפי"];
// "לא" and "אל" are each other's reverse and both real words, so neither is counted.
const FINALS = { כ: "ך", מ: "ם", נ: "ן", פ: "ף", צ: "ץ" };
const toFinal = (w) => w.slice(0, -1) + (FINALS[w.at(-1)] ?? w.at(-1));
const reverse = (w) => [...w].reverse().join("");

const FORWARD = new Set(COMMON);
// Reversing a word also moves its final letter to the front: the reversed form is no real word.
const BACKWARD = new Set(COMMON.map((w) => reverse(w)).concat(COMMON.map((w) => reverse(toFinal(w)))));
const MIN_HITS = 5;

export function looksReversed(text) {
  let forward = 0;
  let backward = 0;
  for (const word of (text || "").split(/[^\u05d0-\u05ea]+/)) {
    if (FORWARD.has(word)) forward++;
    else if (BACKWARD.has(word)) backward++;
  }
  return backward >= MIN_HITS && backward > forward * 3;
}
