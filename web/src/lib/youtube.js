/**
 * Stage 2.3: find video sources, straight from the browser to Google, with
 * the student's own key. Only links and titles are collected; nothing is
 * downloaded or transcribed.
 *
 * Quota matters: one search costs 100 of the day's 10,000 units, so results
 * are cached per query for a week and a quota error stops the run instead of
 * burning retries.
 */

const API = "https://www.googleapis.com/youtube/v3";
const CACHE_KEY = "classroom_yt_cache";
const CACHE_TTL_MS = 7 * 24 * 3600 * 1000;
const PER_TOPIC = 3;
const MIN_MINUTES = 3;
const MAX_MINUTES = 90;

export class YouTubeError extends Error {}

/** "PT1H2M30S" -> minutes (rounded). */
export function parseDuration(iso) {
  const m = /^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$/.exec(iso || "");
  if (!m) return 0;
  const [h, min, s] = [m[1], m[2], m[3]].map((x) => Number(x || 0));
  return Math.round(h * 60 + min + s / 60);
}

/** Drop what is too short to teach or too long to be one sitting, and keep
 *  the search engine's relevance order for the rest. */
export function pickVideos(videos, taken = new Set(), limit = PER_TOPIC) {
  const out = [];
  for (const v of videos) {
    if (taken.has(v.id) || v.minutes < MIN_MINUTES || v.minutes > MAX_MINUTES) continue;
    out.push(v);
    if (out.length === limit) break;
  }
  return out;
}

const VIDEO_ID = /^[\w-]{11}$/;

/** The video id in a YouTube link (watch, youtu.be, embed, shorts, live), or null for anything else. */
export function youtubeId(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (u.protocol !== "https:") return null;
  const host = u.hostname.replace(/^(www|m)\./, "");
  let id = null;
  if (host === "youtu.be") id = u.pathname.slice(1).split("/")[0];
  else if (host === "youtube.com") {
    const [, kind, rest] = u.pathname.split("/");
    id = kind === "watch" ? u.searchParams.get("v") : ["embed", "shorts", "live", "v"].includes(kind) ? rest : null;
  }
  return id && VIDEO_ID.test(id) ? id : null;
}

export function toSource(v) {
  const views = v.views ? `, ${v.views.toLocaleString("he-IL")} צפיות` : "";
  return { url: `https://www.youtube.com/watch?v=${v.id}`, title: `${v.title} — ${v.channel} (${v.minutes} דק׳${views})` };
}

function readCache() {
  try { return JSON.parse(localStorage.getItem(CACHE_KEY)) || {}; } catch { return {}; }
}
function writeCache(c) {
  try { localStorage.setItem(CACHE_KEY, JSON.stringify(c)); } catch { /* storage full: caching is optional */ }
}

async function get(path, params, key) {
  const url = `${API}/${path}?${new URLSearchParams({ ...params, key })}`;
  let res;
  try { res = await fetch(url); } catch { throw new YouTubeError("אין חיבור ל-YouTube"); }
  if (res.ok) return res.json();
  const body = await res.json().catch(() => ({}));
  const reason = body?.error?.errors?.[0]?.reason || "";
  if (reason === "quotaExceeded") throw new YouTubeError("נגמרה מכסת YouTube להיום");
  if (res.status === 400 || res.status === 403)
    throw new YouTubeError(`המפתח של YouTube נדחה (${reason || res.status}). בדוק את ההגבלות שלו`);
  throw new YouTubeError(`שגיאת YouTube ${res.status}`);
}

async function searchOne(query, key) {
  const found = await get("search", {
    part: "snippet", type: "video", maxResults: "8", q: query, videoEmbeddable: "true", safeSearch: "moderate",
  }, key);
  const ids = (found.items || []).map((i) => i.id?.videoId).filter(Boolean);
  if (!ids.length) return [];
  const details = await get("videos", { part: "contentDetails,statistics", id: ids.join(",") }, key);
  const byId = Object.fromEntries((details.items || []).map((d) => [d.id, d]));
  return (found.items || [])
    .filter((i) => byId[i.id?.videoId])
    .map((i) => ({
      id: i.id.videoId,
      title: i.snippet.title,
      channel: i.snippet.channelTitle,
      minutes: parseDuration(byId[i.id.videoId].contentDetails?.duration),
      views: Number(byId[i.id.videoId].statistics?.viewCount || 0),
    }));
}

/**
 * Returns {sources, error}. On a failure partway the sources found so far
 * are kept and the error says why the rest are missing, so the caller can
 * tell the student instead of quietly building from less.
 */
export async function searchSources(subTopics, key, onProgress = () => {}) {
  const cache = readCache();
  const taken = new Set();
  const sources = [];
  for (let i = 0; i < subTopics.length; i++) {
    const query = subTopics[i];
    onProgress(i + 1, subTopics.length, query);
    let videos;
    const hit = cache[query];
    if (hit && Date.now() - hit.at < CACHE_TTL_MS) {
      videos = hit.videos;
    } else {
      try {
        videos = await searchOne(query, key);
      } catch (e) {
        return { sources, error: e instanceof YouTubeError ? e.message : "החיפוש ב-YouTube נכשל" };
      }
      cache[query] = { at: Date.now(), videos };
      writeCache(cache);
    }
    for (const v of pickVideos(videos, taken)) {
      taken.add(v.id);
      sources.push(toSource(v));
    }
  }
  return { sources, error: null };
}
