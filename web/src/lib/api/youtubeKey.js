// Kept only in this browser. It is used for direct calls from the page to
// Google and is never sent to this app's server.
const KEY = "classroom_youtube_api_key";

export const getYoutubeKey = () => localStorage.getItem(KEY) || "";
export const setYoutubeKey = (v) => localStorage.setItem(KEY, v);
export const clearYoutubeKey = () => localStorage.removeItem(KEY);
