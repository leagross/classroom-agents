import { describe, expect, it } from "vitest";
import { parseDuration, pickVideos, toSource } from "./youtube";

describe("parseDuration", () => {
  it.each([["PT1H2M30S", 63], ["PT45M", 45], ["PT30S", 1], ["PT0S", 0], ["", 0], ["garbage", 0]])("%s -> %s", (iso, min) => {
    expect(parseDuration(iso)).toBe(min);
  });
});

describe("pickVideos", () => {
  const v = (id, minutes) => ({ id, minutes });
  it("drops what is too short or too long, keeps relevance order, caps per topic", () => {
    const out = pickVideos([v("a", 2), v("b", 10), v("c", 120), v("d", 20), v("e", 30), v("f", 40)]);
    expect(out.map((x) => x.id)).toEqual(["b", "d", "e"]);
  });
  it("does not offer a video another topic already took", () => {
    expect(pickVideos([v("b", 10), v("d", 20)], new Set(["b"])).map((x) => x.id)).toEqual(["d"]);
  });
});

describe("toSource", () => {
  it("builds a watch link and a readable title", () => {
    const s = toSource({ id: "abc", title: "הרצאה", channel: "ערוץ", minutes: 12, views: 0 });
    expect(s.url).toBe("https://www.youtube.com/watch?v=abc");
    expect(s.title).toContain("הרצאה");
    expect(s.title).toContain("12 דק׳");
  });
});
