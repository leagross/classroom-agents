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

  // A JavaScript exercise can be run right here, in a sandboxed Worker.
  await page.getByRole("textbox", { name: "הפתרון שלך" }).fill("console.log('result:', 1 + 1);");
  await expect(page.getByText("אפשר להריץ את הקוד אצלך בדפדפן")).toBeVisible();
  await page.getByRole("button", { name: "הרץ בדפדפן" }).click();
  await expect(page.locator(".code-output")).toContainText("result: 2");
  // Editing the text after a run clears the stale output.
  await page.getByRole("textbox", { name: "הפתרון שלך" }).fill("throw new Error('boom');");
  await page.getByRole("button", { name: "הרץ בדפדפן" }).click();
  await expect(page.locator(".code-output.error")).toContainText("boom");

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

test("a Python exercise runs through Pyodide, served from our own origin", async ({ page, request }) => {
  const problems = watchProblems(page);
  const plan = { goals: ["לדעת פייתון"], activities: [], homework: "", presentation: false };
  // The topic carries e2e_server.py's marker, so the scripted model answers
  // with a Python exercise instead of the default JavaScript one.
  const created = await request.post("/api/session", { data: { topic: "קורס-python-e2e", plan } });
  const { session_id } = await created.json();

  await page.goto(`/app?lesson=${session_id}`);
  await page.getByRole("button", { name: "לשאלות, תרגול ושיעורי בית" }).click();
  await page.getByRole("button", { name: /לתרגול/ }).click();

  // First run pays for loading Pyodide (web/public/pyodide/, fetched at
  // build time — not a CDN), so give it real time instead of the default.
  await page.getByRole("textbox", { name: "הפתרון שלך" }).fill("print(1 + 1)");
  await page.getByRole("button", { name: "הרץ בדפדפן" }).click();
  await expect(page.locator(".code-output")).toContainText("2", { timeout: 20_000 });

  // The same, already-loaded runtime is reused for a second run — including one that errors.
  await page.getByRole("textbox", { name: "הפתרון שלך" }).fill("print('before'); 1 / 0");
  await page.getByRole("button", { name: "הרץ בדפדפן" }).click();
  await expect(page.locator(".code-output.error")).toContainText("before");
  await expect(page.locator(".code-output.error")).toContainText("ZeroDivisionError");

  expect(problems).toEqual([]);
});
