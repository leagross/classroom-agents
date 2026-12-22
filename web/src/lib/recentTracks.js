// A visitor without an account has only this browser to remember their
// tracks by; an account holder gets them from the server as well.
const KEY = "classroom_recent_tracks";

export const getRecentTrackIds = () => {
  try { return JSON.parse(localStorage.getItem(KEY)) || []; } catch { return []; }
};

export function rememberTrack(id) {
  const ids = [id, ...getRecentTrackIds().filter((x) => x !== id)].slice(0, 30);
  localStorage.setItem(KEY, JSON.stringify(ids));
}
