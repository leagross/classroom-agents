import { expect, test } from "@playwright/test";
import { blockExternal, enterApiKey, watchProblems } from "./helpers";

test.beforeEach(async ({ page }) => blockExternal(page));

test("review session: enter a key, start, ask, get the teacher and a classmate", async ({ page }) => {
  const problems = watchProblems(page);
  await page.goto("/app");

  // Nothing works without a key, and the app says so by disabling the button.
  await page.getByText("חזרה על חומר").click();
  await page.getByPlaceholder(/אלגברה לינארית/).fill("פוטוסינתזה");
  await expect(page.locator("#startBtn")).toBeDisabled();

  await enterApiKey(page);
  await expect(page.locator("#startBtn")).toBeEnabled();
  await page.locator("#startBtn").click();

  const box = page.getByPlaceholder("כתוב כאן, או לחץ על המיקרופון...");
  await box.fill("מה זה כלורופיל?");
  await box.press("Enter");

  await expect(page.getByText("זה ההסבר של המורה.")).toBeVisible();
  await expect(page.getByText("תגובה של תלמיד מהכיתה.").first()).toBeVisible();
  expect(problems).toEqual([]);
});

test("the key stays in this browser and is sent only as a header", async ({ page }) => {
  const seen = [];
  page.on("request", (r) => {
    if (r.url().includes("/api/")) seen.push({ url: r.url(), key: r.headers()["x-anthropic-key"], body: r.postData() || "" });
  });
  await page.goto("/app");
  await enterApiKey(page);
  await page.getByText("חזרה על חומר").click();
  await page.getByPlaceholder(/אלגברה לינארית/).fill("היסטוריה");
  await page.locator("#startBtn").click();
  await page.getByPlaceholder("כתוב כאן, או לחץ על המיקרופון...").fill("שלום");
  await page.keyboard.press("Enter");
  await expect(page.getByText("זה ההסבר של המורה.")).toBeVisible();

  const withKey = seen.filter((r) => r.key);
  expect(withKey.length).toBeGreaterThan(0);
  expect(seen.some((r) => r.body.includes("sk-ant"))).toBe(false); // never in a body
  expect(await page.evaluate(() => localStorage.getItem("classroom_anthropic_api_key"))).toContain("sk-ant");
});

test("planned lesson: intake, plan preview, then the teacher teaches with notes on the board", async ({ page }) => {
  const problems = watchProblems(page);
  await page.goto("/app");
  await enterApiKey(page);
  await page.getByPlaceholder(/אלגברה לינארית/).fill("נגזרות");
  await page.getByRole("button", { name: "30 דקות" }).click();
  await page.locator(".intake-chip", { hasText: "שימושי" }).click();
  await page.locator(".intake-chip", { hasText: "מתחיל" }).click();
  await page.getByRole("button", { name: "הכן מערך שיעור" }).click();

  await expect(page.getByText("פעילות א").first()).toBeVisible(); // the preview shows the plan
  await page.getByRole("button", { name: "התחל לפי המערך" }).click();

  await expect(page.getByText("זה ההסבר של המורה.").first()).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("נקודה מרכזית").first()).toBeVisible(); // board notes reach the board
  // The teacher writes Markdown: it shows as bold steps and a list, not as asterisks in one run of text.
  const teacher = page.locator(".msg.agent").first();
  await expect(teacher.locator("b", { hasText: "שלב 1:" })).toBeVisible();
  await expect(teacher.locator("li")).toHaveCount(2);
  await expect(page.locator(".chat-messages")).not.toContainText("**");
  expect(problems).toEqual([]);
});
