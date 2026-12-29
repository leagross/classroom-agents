import { afterEach, describe, expect, it, vi } from "vitest";
import { getTrack, openUnitClassroom } from "./track";

afterEach(() => vi.unstubAllGlobals());

const answer = (status, body, isJson = true) =>
  vi.stubGlobal("fetch", vi.fn(async () => ({
    ok: status < 400, status,
    json: async () => { if (!isJson) throw new SyntaxError("not json"); return body; },
  })));

describe("a failed request", () => {
  it("shows the server's own message when there is one", async () => {
    answer(502, { detail: "Anthropic דחתה את הבקשה (400): credit balance is too low" });
    await expect(openUnitClassroom("t", "u")).rejects.toThrow("credit balance is too low");
  });
  it("says which status came back when the server sent nothing readable", async () => {
    answer(500, null, false);
    await expect(openUnitClassroom("t", "u")).rejects.toThrow("לא הצלחתי לפתוח את הכיתה (קוד 500)");
  });
  it("does the same when the detail is not text", async () => {
    answer(422, { detail: [{ loc: ["body"], msg: "x" }] });
    await expect(getTrack("t")).rejects.toThrow("(קוד 422)");
  });
});
