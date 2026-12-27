import { describe, expect, it } from "vitest";
import { searchCatalog } from "./catalog";

const course = (title, units) => ({ title, courses: [{ title: "קורס", units }] });
const python = course("פייתון למתחילים", ["משתנים", "לולאות"]);
const product = course("ניהול מוצר", ["ראיונות משתמשים"]);

describe("searchCatalog", () => {
  it("matches the words that carry the subject, not the filler", () => {
    expect(searchCatalog([python, product], "אני רוצה ללמוד פייתון מאפס")).toEqual([python]);
    expect(searchCatalog([python, product], "לולאות")).toEqual([python]);
  });
  it("finds a subject under another name, in either language", () => {
    const english = course("Python for beginners", ["Loops"]);
    const ai = course("פיתוח עם בינה מלאכותית", ["מודלים"]);
    expect(searchCatalog([english, product], "פייתון")).toEqual([english]);
    expect(searchCatalog([python, product], "python")).toEqual([python]);
    expect(searchCatalog([ai, product], "להפוך למפתח AI")).toEqual([ai]);
    expect(searchCatalog([python, product], "product management")).toEqual([product]);
  });
  it("copes with Hebrew prefixes, plurals, final letters and a typo", () => {
    for (const query of ["בלולאות", "לולאה ומשתנה", "משתנ", "ראיון עם משתמש", "ראיונת"]) {
      expect(searchCatalog([python, product], query), query).toHaveLength(1);
    }
  });
  it("does not confuse words that only look alike", () => {
    expect(searchCatalog([python, product], "java")).toEqual([]);
    expect(searchCatalog([python, product], "מוזיקה")).toEqual([]);
  });
  it("shows everything for an empty query and nothing for an unrelated one", () => {
    expect(searchCatalog([python, product], "")).toHaveLength(2);
    expect(searchCatalog([python, product], "בישול איטלקי")).toEqual([]);
  });
});
