import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { blockExternal, watchProblems, FAKE_KEY } from "./helpers";

test.beforeEach(async ({ page }) => {
  await blockExternal(page);
  await page.addInitScript((key) => localStorage.setItem("classroom_anthropic_api_key", key), FAKE_KEY);
});

test("a course from goal to a finished unit and an accepted project stage", async ({ page }) => {
  const problems = watchProblems(page);

  // Start: no courses yet.
  await page.goto("/courses");
  await expect(page.getByText("עוד אין לך מסלולים")).toBeVisible();
  await page.getByText("＋ מסלול חדש").click();

  // Intake and the plan.
  await page.getByPlaceholder(/מפתח AI/).fill("AI");
  await page.getByRole("button", { name: "5 שעות" }).click();
  await page.locator(".intake-chip", { hasText: "שימושי" }).click();
  await page.locator(".intake-chip", { hasText: "מתחיל" }).click();
  await page.getByRole("button", { name: "בנה מסלול" }).click();
  await page.waitForURL(/\/courses\/[^/]+\/plan$/);
  // Why there are no videos is said on the plan itself, not lost when the page changes.
  await expect(page.getByText("לא הוגדר מפתח YouTube")).toBeVisible();

  // Approve the plan, then the project.
  await page.getByRole("button", { name: "אשר מסלול" }).click();
  await page.getByRole("button", { name: "תכנן פרויקט מסכם" }).click();
  await expect(page.locator(".trk-stages")).toBeVisible();
  await page.getByRole("button", { name: "אשר פרויקט" }).click();
  await page.getByText("התחל ללמוד").click();
  await expect(page.locator(".cp-course-block").first()).toBeVisible();
  const courseUrl = page.url();

  // A unit: material, then the quiz (answers 0,1,2,3 are the right ones), then the discussion.
  await page.getByText(/התחל: /).click();
  await expect(page.locator(".um-quiz")).toBeVisible({ timeout: 20_000 });
  for (const [question, option] of [[0, 0], [1, 1], [2, 2], [3, 3]]) {
    await page.locator(".um-quiz fieldset").nth(question).locator("label").nth(option).click();
  }
  await page.getByRole("button", { name: /בדוק תשובות/ }).click();
  await expect(page.getByText(/ציון: 4 מתוך 4/)).toBeVisible();

  await page.getByRole("button", { name: "פתח את הדיון" }).click();
  await expect(page.locator(".disc-msg").first()).toBeVisible();
  await page.locator(".disc-form textarea").fill("למה זה חשוב?");
  await page.getByRole("button", { name: "שלח" }).click();
  await expect(page.locator(".disc-msg")).toHaveCount(4); // opener, the student, the teacher, a classmate
  await expect(page.getByText("היחידה הושלמה")).toBeVisible();

  // From the unit into the live classroom, and back.
  const unitUrl = page.url();
  await page.getByRole("button", { name: "כניסה לכיתה" }).click();
  await page.waitForURL(/\/app\?lesson=/);
  await expect(page.locator(".topic-bar")).toContainText("שלב 1/");
  await expect(page.getByRole("log").getByText("זה ההסבר של המורה.").first()).toBeVisible();
  await page.getByRole("link", { name: /חזרה ליחידה/ }).click();
  await expect(page).toHaveURL(unitUrl);

  // Progress survives a refresh and shows on the list of courses.
  await page.reload();
  await expect(page.locator(".disc-msg")).toHaveCount(4);
  await expect(page.locator(".cn-count")).toContainText("1 מתוך 1");
  await page.goto("/courses");
  await expect(page.locator(".cp-card").first()).toContainText("1 מתוך 1");

  // What an earlier unit left unclear is listed on the course page, linking back to the unit.
  // (The server side is covered by backend/tests/test_weak_spots.py; here only the screen.)
  await page.route("**/api/track/*/weak-spots", (route) => route.fulfill({ json: { items: [
    { unit_id: "u1", unit_title: "מבוא", kind: "quiz", label: "שאלה בבוחן", text: "מה ההבדל בין X ל-Y?" }] } }));
  await page.goto(courseUrl);
  const weak = page.getByRole("region", { name: "כדאי לחזור על" });
  await expect(weak).toContainText("מה ההבדל בין X ל-Y?");
  await expect(weak.getByRole("link", { name: "מבוא" })).toHaveAttribute("href", /\/unit\/u1$/);
  expect((await new AxeBuilder({ page }).include("[aria-label='כדאי לחזור על']").withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze()).violations).toEqual([]);
  await page.unroute("**/api/track/*/weak-spots");

  // Approving shared it. Asking for the same goal again offers the ready course.
  await page.goto("/courses/new");
  await page.getByPlaceholder(/מפתח AI/).fill("AI");
  await page.getByRole("button", { name: "5 שעות" }).click();
  await page.locator(".intake-chip", { hasText: "שימושי" }).click();
  await page.locator(".intake-chip", { hasText: "מתחיל" }).click();
  const title = (await (await page.request.get("/api/catalog")).json()).courses[0].title;
  await page.getByPlaceholder(/מפתח AI/).fill(title);
  await page.getByRole("button", { name: "בנה מסלול" }).click();
  await expect(page.getByRole("button", { name: "לבנות קורס חדש בכל זאת" })).toBeVisible();
  await page.getByText("דיווח על תוכן").first().click();
  await page.getByRole("button", { name: "שלח דיווח" }).first().click();
  await expect(page.getByText("תודה, הדיווח התקבל.")).toBeVisible();
  await page.getByRole("button", { name: "ללמוד את הקורס הזה" }).first().click();
  await expect(page.getByText("הקורס הזה נלקח מהקטלוג.")).toBeVisible(); // the copy, not the shared one
  expect(page.url()).not.toBe(courseUrl);
  await page.getByText(/התחל: /).click();
  await expect(page.getByRole("button", { name: "פתח את הדיון" })).toBeVisible(); // their own discussion

  // The project: submit the first stage and have it accepted.
  await page.goto(courseUrl + "/project");
  await page.locator(".pw-submit textarea").fill('print("hi")');
  await page.getByRole("button", { name: "הגש לבדיקה" }).click();
  await expect(page.locator(".pw-stage.accepted")).toBeVisible();

  expect(problems).toEqual([]);
});

test("discussion screen: a refused off-topic message shows the notice and is kept in the box", async ({ page }) => {
  // The UI half only: the server's topic gate is covered by backend/tests/test_discussion.py,
  // so the API is stubbed here to answer "off topic".
  await page.route("**/api/track/*/unit/*/discussion/message", async (route) => {
    await route.fulfill({
      json: { accepted: false, notice: "הדיון הזה עוסק רק בנושא", added: [], unit: { discussion: { messages: [], student_messages: 0 } } },
    });
  });
  await page.route("**/api/track/*/unit/*", (route) => route.request().method() === "GET"
    ? route.fulfill({ json: { id: "u1", title: "יחידה", goal: "מטרה", generated: true, attempts: [], quiz: [], quiz_grounded: true,
        components: [{ index: 0, kind: "discussion", title: "דיון", topic: "נושא" }],
        discussion: { student_messages: 0, messages: [{ role: "teacher", name: "המורה", text: "פתיחה" }] } } })
    : route.fallback());
  await page.route("**/api/track/t1", (route) => route.fulfill({ json: {
    id: "t1", approved: true, state: "building_presentations", uploads: [], work: null, project: {}, last_edit: null,
    progress: { units: { u1: {} }, done_units: 0, total_units: 1, next_unit: "u1" },
    track: { id: "t1", title: "מסלול", minutes: 10, courses: [{ id: "c", title: "קורס", units: [{ id: "u1", title: "יחידה", minutes: 10, components: [] }] }] } } }));
  await page.goto("/courses/t1/unit/u1");
  await page.locator(".disc-form textarea").fill("מה המתכון לעוגה?");
  await page.getByRole("button", { name: "שלח" }).click();
  await expect(page.getByText("הדיון הזה עוסק רק בנושא")).toBeVisible();
  await expect(page.locator(".disc-msg")).toHaveCount(1);
  await expect(page.locator(".disc-form textarea")).toHaveValue("מה המתכון לעוגה?");
});
