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
  it("shows everything for an empty query and nothing for an unrelated one", () => {
    expect(searchCatalog([python, product], "")).toHaveLength(2);
    expect(searchCatalog([python, product], "בישול איטלקי")).toEqual([]);
  });
});
