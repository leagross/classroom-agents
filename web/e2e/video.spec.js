import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { blockExternal, watchProblems } from "./helpers";

test.beforeEach(async ({ page }) => {
  await blockExternal(page);
});

test("a video plays inside the unit, and nothing is loaded from YouTube until play is pressed", async ({ page }) => {
  const problems = watchProblems(page);
  const requested = [];
  page.on("request", (r) => { if (/youtube|ytimg|ggpht/.test(new URL(r.url()).hostname)) requested.push(r.url()); });

  // The server's side (what a unit contains) is covered by the backend tests; only the screen is checked here.
  await page.route("**/api/track/*/unit/*", (route) => route.request().method() === "GET"
    ? route.fulfill({ json: { id: "u1", title: "יחידה", goal: "מטרה", generated: true, attempts: [], quiz: [], quiz_grounded: false,
        components: [
          { index: 0, kind: "watching", title: "הרצאה על לולאות", url: "https://www.youtube.com/watch?v=dQw4w9WgXcQ" },
          { index: 1, kind: "reading", title: "מאמר", url: "https://example.com/article" },
          { index: 2, kind: "discussion", title: "דיון", topic: "נושא" }],
        discussion: null } })
    : route.fallback());
  await page.route("**/api/track/t1", (route) => route.fulfill({ json: {
    id: "t1", approved: true, state: "building_presentations", uploads: [], work: null, project: {}, last_edit: null,
    progress: { units: { u1: {} }, done_units: 0, total_units: 1, next_unit: "u1" },
    track: { id: "t1", title: "מסלול", minutes: 10, courses: [{ id: "c", title: "קורס", units: [{ id: "u1", title: "יחידה", minutes: 10, components: [] }] }] } } }));

  await page.goto("/courses/t1/unit/u1");
  const play = page.getByRole("button", { name: "נגן את הסרטון: הרצאה על לולאות" });
  await expect(play).toBeVisible();
  await expect(page.locator("iframe")).toHaveCount(0);
  expect(requested).toEqual([]); // not even a thumbnail
  await expect(page.getByRole("link", { name: "לפתיחה ביוטיוב" })).toHaveAttribute("href", /dQw4w9WgXcQ/);
  await expect(page.getByRole("link", { name: "https://example.com/article" })).toBeVisible(); // other links stay links

  const before = await new AxeBuilder({ page }).include(".ve-wrap").withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(before.violations).toEqual([]);

  await play.click();
  const frame = page.locator("iframe[title='הרצאה על לולאות']");
  await expect(frame).toHaveAttribute("src", /^https:\/\/www\.youtube-nocookie\.com\/embed\/dQw4w9WgXcQ\?/);
  await expect(frame).toHaveAttribute("allowfullscreen", "");
  await expect(frame).toHaveAttribute("referrerpolicy", "strict-origin-when-cross-origin");
  expect(problems).toEqual([]);
});
