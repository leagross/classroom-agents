import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { blockExternal, watchProblems, FAKE_KEY } from "./helpers";

const fixture = (name) => path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures", name);

test.beforeEach(async ({ page }) => {
  await blockExternal(page);
  await page.addInitScript((key) => localStorage.setItem("classroom_anthropic_api_key", key), FAKE_KEY);
});

test("a PDF is read in the browser; a backwards-Hebrew PDF and a scan are refused with the reason", async ({ page }) => {
  const problems = watchProblems(page);
  await page.goto("/courses/new");
  await page.getByPlaceholder(/מפתח AI/).fill("להבין מחסניות ותורים");

  // fixtures/notes.pdf: Hebrew as Word writes it. reversed.pdf: the same text that pdf.js reads out backwards.
  // scanned.pdf: a page with a picture and no text. See fixtures/README.md.
  await page.setInputFiles("input[type=file]", [fixture("notes.pdf"), fixture("reversed.pdf"), fixture("scanned.pdf")]);

  await expect(page.locator(".trk-upload")).toHaveCount(1);
  await expect(page.locator(".trk-upload")).toContainText("notes");
  await expect(page.getByRole("alert").filter({ hasText: "reversed.pdf" })).toContainText("בסדר הפוך");
  await expect(page.getByRole("alert").filter({ hasText: "scanned.pdf" })).toContainText("סרוק");
  const axe = await new AxeBuilder({ page }).include(".trk-uploads").withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(axe.violations).toEqual([]);

  // What reaches the server is the text of the PDF, read here.
  await page.getByRole("button", { name: "5 שעות" }).click();
  await page.locator(".intake-chip", { hasText: "שימושי" }).click();
  await page.locator(".intake-chip", { hasText: "מתחיל" }).click();
  const sent = page.waitForRequest((r) => r.url().endsWith("/api/track/draft"));
  await page.getByRole("button", { name: "בנה מסלול" }).click();
  const body = (await sent).postDataJSON();
  expect(body.uploads).toHaveLength(1);
  expect(body.uploads[0].text).toContain("מילת-בדיקה-ייחודית");
  await page.waitForURL(/\/courses\/[^/]+\/plan$/);
  expect(problems).toEqual([]);
});
