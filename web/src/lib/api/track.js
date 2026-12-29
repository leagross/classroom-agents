import { API_BASE, authHeaders } from "./client";

/** The server answers a failed build with {message, issues}; everything else
 *  with a plain string. Both become one readable Error. */
async function call(path, options, fallback) {
  const res = await fetch(API_BASE + path, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    if (d && typeof d === "object" && !Array.isArray(d)) {
      const issues = (d.issues || []).map((i) => "• " + i).join("\n");
      const text = [d.message, issues].filter(Boolean).join("\n");
      if (text) throw new Error(text);
    }
    // No message from the server at all (a crash, a proxy): say at least which status came back.
    throw new Error(typeof d === "string" && d ? d : `${fallback} (קוד ${res.status})`);
  }
  return data;
}

export const analyzeGoal = (goal, profile) =>
  call("/api/track/analyze", {
    method: "POST", headers: authHeaders(), body: JSON.stringify({ goal, profile }),
  }, "ניתוח המטרה נכשל"); // { sub_topics, prerequisites }

export const draftTrack = (goal, profile, { sources = [], sub_topics, prerequisites, uploads = [] } = {}) =>
  call("/api/track/draft", {
    method: "POST", headers: authHeaders(),
    body: JSON.stringify({ goal, profile, sources, sub_topics, prerequisites, uploads }),
  }, "בניית המסלול נכשלה");

export const getTrack = (id) => call("/api/track/" + id, {}, "המסלול לא נמצא");

export const approveTrack = (id) =>
  call(`/api/track/${id}/approve`, { method: "POST" }, "האישור נכשל");

export const editTrack = (id, feedback) =>
  call(`/api/track/${id}/edit`, {
    method: "POST", headers: authHeaders(), body: JSON.stringify({ feedback }),
  }, "עדכון המסלול נכשל");

export const defineProject = (id, feedback = "") =>
  call(`/api/track/${id}/project`, {
    method: "POST", headers: authHeaders(), body: JSON.stringify({ feedback }),
  }, "בניית הפרויקט נכשלה");

export const approveProject = (id) =>
  call(`/api/track/${id}/project/approve`, { method: "POST" }, "אישור הפרויקט נכשל");

export const startProjectWork = (id) =>
  call(`/api/track/${id}/project/start`, { method: "POST" }, "פתיחת הפרויקט נכשלה");

export const submitStage = (id, index, text) =>
  call(`/api/track/${id}/project/stage/${index}/submit`, {
    method: "POST", headers: authHeaders(), body: JSON.stringify({ text }),
  }, "ההגשה נכשלה");

export const getUnit = (id, unitId) => call(`/api/track/${id}/unit/${unitId}`, {}, "טעינת היחידה נכשלה");

export const generateUnit = (id, unitId) =>
  call(`/api/track/${id}/unit/${unitId}/content`, { method: "POST", headers: authHeaders() },
    "כתיבת היחידה נכשלה");

export const gradeUnitQuiz = (id, unitId, answers) =>
  call(`/api/track/${id}/unit/${unitId}/quiz`, {
    method: "POST", headers: authHeaders(), body: JSON.stringify({ answers }),
  }, "בדיקת הבוחן נכשלה");

export const listTracks = (ids) =>
  call("/api/tracks?ids=" + encodeURIComponent(ids.join(",")), {}, "טעינת המסלולים נכשלה");

export const openDiscussion = (id, unitId) =>
  call(`/api/track/${id}/unit/${unitId}/discussion/open`, { method: "POST", headers: authHeaders() },
    "פתיחת הדיון נכשלה");

export const sendDiscussionMessage = (id, unitId, text) =>
  call(`/api/track/${id}/unit/${unitId}/discussion/message`, {
    method: "POST", headers: authHeaders(), body: JSON.stringify({ text }),
  }, "שליחת ההודעה נכשלה");

/** A price range before anything is built (no model call, no key). */
export const estimateTrackCost = (minutes, uploads = 0) =>
  call(`/api/track/estimate?minutes=${minutes}&uploads=${uploads}`, {}, "לא ניתן היה להעריך עלות");

/** The live-classroom session for a unit (planned on first entry, then reused). */
export const openUnitClassroom = (id, unitId) =>
  call(`/api/track/${id}/unit/${unitId}/classroom`, { method: "POST", headers: authHeaders() },
    "לא הצלחתי לפתוח את הכיתה"); // { session_id }

// The shared catalog: courses other students built and chose to share.
export const listCatalog = () => call("/api/catalog", {}, "טעינת הקטלוג נכשלה"); // { courses }

export const takeCourse = (entryId) =>
  call(`/api/catalog/${entryId}/take`, { method: "POST" }, "לא הצלחתי להוסיף את הקורס"); // { track_id }

export const publishTrack = (id) => call(`/api/track/${id}/publish`, { method: "POST" }, "השיתוף נכשל");

export const unpublishTrack = (id) => call(`/api/track/${id}/unpublish`, { method: "POST" }, "ההסרה נכשלה");

export const reportCourse = (entryId, reason, note) =>
  call(`/api/catalog/${entryId}/report`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ reason, note }),
  }, "שליחת הדיווח נכשלה");

export const listReported = () => call("/api/admin/catalog", {}, "טעינת הדיווחים נכשלה"); // admins only -> { courses, removed }

export const removeCourse = (entryId) =>
  call(`/api/admin/catalog/${entryId}/remove`, { method: "POST" }, "ההסרה נכשלה");

export const restoreCourse = (entryId) =>
  call(`/api/admin/catalog/${entryId}/restore`, { method: "POST" }, "השחזור נכשל");

export const dismissReports = (entryId) =>
  call(`/api/admin/catalog/${entryId}/dismiss`, { method: "POST" }, "הפעולה נכשלה");

/** What the student has not got right yet, across the whole track: [{unit_id, unit_title, kind, label, text}]. */
export const getWeakSpots = (id) => call(`/api/track/${id}/weak-spots`, {}, "טעינת נקודות החיזוק נכשלה");

/** Carry out one of the advisor's options for the plan (an edit, maybe with a new time budget or depth). */
export const applyAdvice = (id, index) =>
  call(`/api/track/${id}/advice/${index}`, { method: "POST", headers: authHeaders() }, "ביצוע האפשרות נכשל");
