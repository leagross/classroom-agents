import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { blockExternal, watchProblems, FAKE_KEY } from "./helpers";

test.beforeEach(async ({ page }) => {
  await blockExternal(page);
  await page.addInitScript((key) => localStorage.setItem("classroom_anthropic_api_key", key), FAKE_KEY);
});

test("after the lesson: a question, practice, homework and a summary", async ({ page, request }) => {
  const problems = watchProblems(page);
  // A lesson whose plan has nothing left to teach, so it is over on arrival.
  const plan = { goals: ["להבין לולאות"], activities: [], homework: "", presentation: false };
  const created = await request.post("/api/session", { data: { topic: "פייתון", plan: { ...plan, activities: [] } } });
  const { session_id } = await created.json();

  await page.goto(`/app?lesson=${session_id}`);
  await page.getByRole("button", { name: "לשאלות, תרגול ושיעורי בית" }).click();

  await page.getByRole("textbox", { name: "יש לך שאלה על השיעור?" }).fill("למה?");
  await page.getByRole("button", { name: "שאל", exact: true }).click();
  await page.getByRole("button", { name: "הבנתי" }).click();
  await page.getByRole("button", { name: /לתרגול/ }).click();

  await page.getByRole("textbox", { name: "הפתרון שלך" }).fill("return 1");
  await page.getByRole("button", { name: "הגש לבדיקה" }).click();
  await page.getByRole("button", { name: "למשוב ולשיעורי הבית" }).click();

  await page.getByRole("textbox", { name: "ההגשה שלך" }).fill("עשיתי");
  await page.getByRole("button", { name: "הגש", exact: true }).click();
  await expect(page.getByText("ציון: 90")).toBeVisible();
  await page.getByRole("button", { name: "לסיכום" }).click();
  await expect(page.getByText("שיעורי בית: ציון 90")).toBeVisible();

  const axe = await new AxeBuilder({ page }).include(".al").analyze();
  expect(axe.violations).toEqual([]);

  // Where the student stopped survives a reload.
  await page.reload();
  await page.getByRole("button", { name: "לשאלות, תרגול ושיעורי בית" }).click();
  await expect(page.getByText("שיעורי בית: ציון 90")).toBeVisible();
  expect(problems).toEqual([]);
});
