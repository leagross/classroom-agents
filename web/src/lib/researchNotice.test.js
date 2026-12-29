import { describe, expect, it } from "vitest";
import { countVideos, researchNotice } from "./researchNotice";

const track = (...urls) => ({ courses: [{ units: [{ components: urls.map((url) => ({ kind: "watching", url })) }] }] });
const VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ";

describe("researchNotice", () => {
  it("counts only YouTube videos in the plan", () => {
    expect(countVideos(track(VIDEO, "https://he.wikipedia.org/wiki/x", ""))).toBe(1);
    expect(countVideos(null)).toBe(0);
  });
  it("says why there are no videos when the search could not run", () => {
    expect(researchNotice({ problems: ["לא הוגדר מפתח YouTube"], track: track() })).toBe("לא הוגדר מפתח YouTube.");
    expect(researchNotice({ problems: ["המפתח של YouTube נדחה (forbidden)"], track: track() })).toContain("נדחה");
  });
  it("says so when the search ran and found nothing", () => {
    expect(researchNotice({ track: track() })).toContain("לא החזיר סרטונים");
  });
  it("says when videos were found but the plan does not use them, and how many it does use", () => {
    expect(researchNotice({ videosFound: 6, track: track() })).toContain("נמצאו 6 סרטונים, אבל המסלול שנבנה לא כולל אף אחד");
    expect(researchNotice({ videosFound: 6, track: track(VIDEO, VIDEO) })).toBe("המסלול כולל 2 סרטונים מתוך 6 שנמצאו.");
  });
});
