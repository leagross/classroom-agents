import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { blockExternal, enterApiKey, FAKE_KEY } from "./helpers";

// Automated checks catch roughly a third of accessibility problems (contrast,
// missing names and labels, ARIA misuse, landmarks). The rest is in the
// keyboard and screen-reader tests below and in the code review notes.
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

const found = [];
test.beforeEach(() => { found.length = 0; });

async function audit(page, label) {
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  for (const v of violations) found.push(`${label}: ${v.id} (${v.impact}) ${v.nodes.length}× ${v.nodes[0].target.join(" ")}`);
}

test.beforeEach(async ({ page }) => {
  await blockExternal(page);
  await page.addInitScript((key) => localStorage.setItem("classroom_anthropic_api_key", key), FAKE_KEY);
});

test("the pages have no automatically detectable WCAG A/AA problems", async ({ page }) => {
  for (const [path, ready] of [["/", "main, #root > *"], ["/pricing", "#root > *"], ["/app", "#startBtn"], ["/courses", ".cp-card"]]) {
    await page.goto(path);
    await page.waitForSelector(ready);
    await audit(page, path);
  }
  expect(found).toEqual([]);
});

test("every screen of a course, in the states a student really sees, passes the same checks", async ({ page }) => {
  await page.goto("/courses/new");
  await page.getByPlaceholder(/מפתח AI/).fill("AI");
  await page.getByRole("button", { name: "5 שעות" }).click();
  await expect(page.getByRole("note")).toContainText("בניית המסלול: $");
  await audit(page, "new course form with the estimate");
  await page.getByRole("button", { name: "5 שעות" }).click();
  await page.locator(".intake-chip", { hasText: "שימושי" }).click();
  await page.locator(".intake-chip", { hasText: "מתחיל" }).click();
  await page.getByRole("button", { name: "בנה מסלול" }).click();
  await page.waitForURL(/\/plan$/);
  await page.waitForSelector(".trk");
  await audit(page, "plan");
  await page.getByRole("button", { name: "אשר מסלול" }).click();
  await page.getByRole("button", { name: "תכנן פרויקט מסכם" }).click();
  await page.waitForSelector(".trk-stages");
  await audit(page, "plan with project");
  await page.getByRole("button", { name: "אשר פרויקט" }).click();
  await page.getByText("התחל ללמוד").click();
  await page.waitForSelector(".cp-course-block");
  await audit(page, "course home");

  await page.getByText(/התחל: /).click();
  await page.waitForSelector(".um-quiz");
  await audit(page, "unit");
  for (const [q, o] of [[0, 0], [1, 1], [2, 2], [3, 3]]) await page.locator(".um-quiz fieldset").nth(q).locator("label").nth(o).click();
  await page.getByRole("button", { name: /בדוק תשובות/ }).click();
  await page.getByText(/ציון:/).waitFor();
  await page.getByRole("button", { name: "פתח את הדיון" }).click();
  await page.locator(".disc-msg").first().waitFor();
  await audit(page, "unit with graded quiz and discussion");

  await page.goto(page.url().replace(/\/unit\/.*/, "/project"));
  await page.waitForSelector(".pw-stage");
  // An empty field still reads right-to-left; typed English flips it.
  const box = page.locator(".pw-stage textarea").first();
  if (await box.count()) {
    await expect(box).toHaveCSS("direction", "rtl");
    await box.fill("hello");
    await expect(box).toHaveCSS("direction", "ltr");
  }
  await audit(page, "project");
  expect(found).toEqual([]);
});

test("the settings dialog works from the keyboard and gives focus back", async ({ page }) => {
  await page.goto("/app");
  const opener = page.getByTitle("מפתח API אישי");
  await opener.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await expect(dialog).toHaveAccessibleName(/.+/);
  await audit(page, "settings dialog");
  expect(found).toEqual([]);
  found.length = 0;
  expect(await dialog.evaluate((d) => d.contains(document.activeElement))).toBe(true); // focus moved in

  for (let i = 0; i < 12; i++) { // Tab never escapes the dialog
    await page.keyboard.press("Tab");
    expect(await dialog.evaluate((d) => d.contains(document.activeElement))).toBe(true);
  }
  for (let i = 0; i < 12; i++) { // nor does Shift+Tab
    await page.keyboard.press("Shift+Tab");
    expect(await dialog.evaluate((d) => d.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(opener).toBeFocused();
});

test("the chat is a live log, and a finished reply lands in it", async ({ page }) => {
  await page.goto("/app");
  await enterApiKey(page);
  await page.getByText("חזרה על חומר").click();
  await page.getByPlaceholder(/אלגברה לינארית/).fill("פוטוסינתזה");
  await page.locator("#startBtn").click();
  const log = page.getByRole("log", { name: "השיחה בכיתה" });
  await expect(log).toHaveAttribute("aria-live", "polite");
  await page.getByPlaceholder("כתוב כאן, או לחץ על המיקרופון...").fill("שלום");
  await page.keyboard.press("Enter");
  await expect(log.getByText("זה ההסבר של המורה.")).toBeVisible();
  await audit(page, "chat");
  expect(found).toEqual([]);
  // Text typed in either language follows its own direction.
  await expect(page.getByPlaceholder("כתוב כאן, או לחץ על המיקרופון...")).toHaveAttribute("dir", "auto");
});

test("moving between course pages changes the title, and moves focus to the new content", async ({ page }) => {
  await page.goto("/courses/new");
  await page.getByPlaceholder(/מפתח AI/).fill("AI");
  await page.getByRole("button", { name: "5 שעות" }).click();
  await page.locator(".intake-chip", { hasText: "שימושי" }).click();
  await page.locator(".intake-chip", { hasText: "מתחיל" }).click();
  await page.getByRole("button", { name: "בנה מסלול" }).click();
  await page.waitForURL(/\/plan$/);
  await page.getByRole("button", { name: "אשר מסלול" }).click();
  await page.getByRole("button", { name: "תכנן פרויקט מסכם" }).click();
  await page.waitForSelector(".trk-stages");
  await page.getByRole("button", { name: "אשר פרויקט" }).click();
  await page.getByText("התחל ללמוד").click();
  await page.waitForSelector(".cp-course-block");
  await expect(page).toHaveTitle(/מסלול.*כיתה של סוכנים/);
  await expect(page.locator("main")).toBeFocused();

  await page.getByText(/התחל: /).click();
  await page.waitForSelector(".um-quiz");
  await expect(page).toHaveTitle(/מבוא/);
  await expect(page.locator("main")).toBeFocused();

  // The skip link is the first stop for the keyboard and lands on the content.
  await page.goto("/courses");
  await page.keyboard.press("Tab");
  await expect(page.getByText("דלג לתוכן")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
});

test("progress bars and status marks have words, code stays left-to-right", async ({ page }) => {
  await page.goto("/courses/new");
  await page.getByPlaceholder(/מפתח AI/).fill("AI");
  await page.getByRole("button", { name: "5 שעות" }).click();
  await page.locator(".intake-chip", { hasText: "שימושי" }).click();
  await page.locator(".intake-chip", { hasText: "מתחיל" }).click();
  await page.getByRole("button", { name: "בנה מסלול" }).click();
  await page.waitForURL(/\/plan$/);
  await page.getByRole("button", { name: "אשר מסלול" }).click();
  await page.getByRole("button", { name: "תכנן פרויקט מסכם" }).click();
  await page.waitForSelector(".trk-stages");
  await page.getByRole("button", { name: "אשר פרויקט" }).click();
  await page.getByText("התחל ללמוד").click();
  const bar = page.getByRole("progressbar").first();
  await expect(bar).toHaveAttribute("aria-valuetext", /0 מתוך 1 יחידות/);
  await expect(page.locator(".cn-unit .sr-only").first()).toContainText("טרם נפתחה");
  await page.getByText(/התחל: /).click();
  await page.waitForSelector(".um-quiz");
  for (const block of await page.locator(".st-code").all()) await expect(block).toHaveAttribute("dir", "ltr");
});
