import { describe, expect, it } from "vitest";
import { looksReversed } from "./hebrewOrder";

const forward = "זה הוא הספר של המורה. את הדבר הזה עם כל הילדים, או גם אבל לא הם. מה לפי הכלל אם היא כאן. ".repeat(2);
const reverseLines = (text) => text.split(". ").map((line) => [...line].reverse().join("")).join(". ");

describe("looksReversed", () => {
  it("does not flag ordinary Hebrew, or text with too few common words to tell", () => {
    expect(looksReversed(forward)).toBe(false);
    expect(looksReversed("שלום עולם")).toBe(false);
    expect(looksReversed("")).toBe(false);
    expect(looksReversed(null)).toBe(false);
  });
  it("flags Hebrew stored in visual order, where each line comes out backwards", () => {
    expect(looksReversed(reverseLines(forward))).toBe(true);
  });
  it("is not fooled by the words that are real in both directions", () => {
    expect(looksReversed("לא אל לא אל לא אל לא אל לא אל לא אל")).toBe(false);
  });
});
