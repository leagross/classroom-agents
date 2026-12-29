import { youtubeId } from "./youtube";

/** How many components of the track play a YouTube video. */
export const countVideos = (track) =>
  (track?.courses || []).flatMap((c) => c.units).flatMap((u) => u.components).filter((k) => youtubeId(k.url)).length;

/**
 * What the student is told about the sources the research found, once the plan is built. It used to
 * be a message set while building and thrown away when the plan opened, so a missing key, a rejected
 * key or a search that found nothing all looked the same: a plan with no videos and no reason.
 *   problems: what went wrong while searching (texts); videosFound: how many videos the search found.
 */
export function researchNotice({ problems = [], videosFound = 0, track }) {
  const parts = [...problems];
  const used = countVideos(track);
  if (!parts.length && videosFound === 0) parts.push("החיפוש ביוטיוב לא החזיר סרטונים מתאימים לנושאים");
  if (videosFound > 0 && used === 0) {
    parts.push(`נמצאו ${videosFound} סרטונים, אבל המסלול שנבנה לא כולל אף אחד מהם. אפשר לבנות שוב, או לבקש בשינוי להוסיף סרטון ליחידה`);
  } else if (videosFound > 0) {
    parts.push(`המסלול כולל ${used} סרטונים מתוך ${videosFound} שנמצאו`);
  }
  return parts.length ? parts.join(". ") + "." : "";
}
