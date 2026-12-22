import { describe, expect, it } from "vitest";
import { formatMinutes } from "./trackView";
import { getRecentTrackIds, rememberTrack } from "./recentTracks";

describe("formatMinutes", () => {
  it("shows minutes under an hour, hours and minutes above", () => {
    expect(formatMinutes(35)).toBe("35 דק׳");
    expect(formatMinutes(90)).toBe("1 שע׳ 30 דק׳");
    expect(formatMinutes(120)).toBe("2 שע׳");
  });
});

describe("recent tracks", () => {
  it("remembers the newest first, without duplicates", () => {
    rememberTrack("a"); rememberTrack("b"); rememberTrack("a");
    expect(getRecentTrackIds()).toEqual(["a", "b"]);
  });
  it("survives corrupted storage", () => {
    localStorage.setItem("classroom_recent_tracks", "{not json");
    expect(getRecentTrackIds()).toEqual([]);
  });
});
