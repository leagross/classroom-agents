import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { blockExternal } from "./helpers";

test("a plan the automatic reviewer still has remarks about shows them, and can still be approved", async ({ page }) => {
  await blockExternal(page);
  // The server's side (the reviewer loop that produces the remarks) is covered by backend/tests/test_track_builder.py.
  await page.route("**/api/track/t1", (route) => route.fulfill({ json: {
    id: "t1", approved: false, state: "awaiting_approval", uploads: [], work: null, project: {}, last_edit: null, feedback: "",
    sources_unavailable: false, usage: { calls: 0 }, progress: { units: {}, done_units: 0, total_units: 1, next_unit: null },
    review_notes: ["יחידה c6u1 מכסה את כל הנושאים בקריאה אחת של 16 דקות"],
    track: { id: "t1", title: "ווריפיקציה", minutes: 60, version: 1, courses: [{ id: "c", title: "קורס", minutes: 60, units: [{
      id: "c6u1", title: "תוכנית ווריפיקציה", goal: "להבין", depth: "expert", minutes: 60,
      components: [{ kind: "reading", title: "קריאה", url: "", upload_id: "", topic: "", minutes: 16 },
                   { kind: "quiz", title: "בוחן", url: "", upload_id: "", topic: "", minutes: 5 },
                   { kind: "discussion", title: "דיון", url: "", upload_id: "", topic: "נושא", minutes: 5 }] }] }] } } }));
  await page.goto("/courses/t1/plan");
  const remarks = page.getByRole("region", { name: "הערות הבודק האוטומטי" });
  await expect(remarks).toContainText("מכסה את כל הנושאים בקריאה אחת");
  await expect(remarks).toContainText("רוצה לשנות");
  await expect(page.getByRole("button", { name: "אשר מסלול" })).toBeEnabled();
  const axe = await new AxeBuilder({ page }).include("[aria-label='הערות הבודק האוטומטי']")
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(axe.violations).toEqual([]);
});
