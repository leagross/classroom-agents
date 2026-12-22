/**
 * Stage 2.3, reading side: articles to read for each sub-topic, found on
 * Hebrew Wikipedia. It needs no key and allows calls straight from the
 * browser, so like the YouTube search nothing passes through this app's
 * server. Wikipedia is a deliberately modest source — good for explanations
 * of established topics, thin for fast-moving ones — and a general web
 * search would be a separate provider behind the same {url, title} shape.
 */

const API = "https://he.wikipedia.org/w/api.php";
const PER_TOPIC = 2;

export function wikiUrl(title) {
  return "https://he.wikipedia.org/wiki/" + encodeURIComponent(title.replace(/ /g, "_"));
}

async function searchOne(query) {
  const params = new URLSearchParams({
    action: "query", list: "search", srsearch: query, srlimit: "5", format: "json", origin: "*",
  });
  const res = await fetch(`${API}?${params}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const data = await res.json();
  return (data?.query?.search || []).map((r) => r.title);
}

/** Returns {sources, error}; a failure keeps what was found so far. */
export async function searchReadings(subTopics) {
  const seen = new Set();
  const sources = [];
  for (const topic of subTopics) {
    let titles;
    try {
      titles = await searchOne(topic);
    } catch {
      return { sources, error: "החיפוש בוויקיפדיה נכשל" };
    }
    let added = 0;
    for (const t of titles) {
      if (seen.has(t) || added === PER_TOPIC) continue;
      seen.add(t);
      added++;
      sources.push({ url: wikiUrl(t), title: `${t} — ויקיפדיה` });
    }
  }
  return { sources, error: null };
}
