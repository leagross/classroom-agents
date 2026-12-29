import { expect, test } from "@playwright/test";
import { blockExternal, FAKE_KEY } from "./helpers";

test("videos were found but the plan uses none: the plan says so, instead of staying silent", async ({ page }) => {
  await blockExternal(page);
  await page.addInitScript(([anthropic, youtube]) => {
    localStorage.setItem("classroom_anthropic_api_key", anthropic);
    localStorage.setItem("classroom_youtube_api_key", youtube);
  }, [FAKE_KEY, "AIza-not-a-real-key"]);
  // Google's answers, stubbed (registered after blockExternal, so these win): three videos for the one sub-topic.
  const ids = ["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"];
  await page.route("https://www.googleapis.com/youtube/v3/search**", (route) => route.fulfill({ json: {
    items: ids.map((id) => ({ id: { videoId: id }, snippet: { title: `הרצאה ${id}`, channelTitle: "ערוץ" } })) } }));
  await page.route("https://www.googleapis.com/youtube/v3/videos**", (route) => route.fulfill({ json: {
    items: ids.map((id) => ({ id, contentDetails: { duration: "PT12M" }, statistics: { viewCount: "1000" } })) } }));

  await page.goto("/courses/new");
  await page.getByPlaceholder(/מפתח AI/).fill("להבין מחסניות ותורים");
  await page.getByRole("button", { name: "5 שעות" }).click();
  await page.locator(".intake-chip", { hasText: "שימושי" }).click();
  await page.locator(".intake-chip", { hasText: "מתחיל" }).click();
  await page.getByRole("button", { name: "בנה מסלול" }).click();
  await page.waitForURL(/\/courses\/[^/]+\/plan$/);

  await expect(page.getByText("נמצאו 3 סרטונים, אבל המסלול שנבנה לא כולל אף אחד מהם")).toBeVisible();
  await expect(page.getByText("לא הוגדר מפתח YouTube")).toHaveCount(0);
});

test("a rejected YouTube key is named on the plan", async ({ page }) => {
  await blockExternal(page);
  await page.addInitScript(([anthropic, youtube]) => {
    localStorage.setItem("classroom_anthropic_api_key", anthropic);
    localStorage.setItem("classroom_youtube_api_key", youtube);
  }, [FAKE_KEY, "AIza-restricted-key"]);
  await page.route("https://www.googleapis.com/youtube/v3/search**", (route) => route.fulfill({
    status: 403, json: { error: { errors: [{ reason: "referrerNotAllowed" }], message: "blocked" } } }));

  await page.goto("/courses/new");
  await page.getByPlaceholder(/מפתח AI/).fill("להבין מחסניות ותורים");
  await page.getByRole("button", { name: "5 שעות" }).click();
  await page.locator(".intake-chip", { hasText: "שימושי" }).click();
  await page.locator(".intake-chip", { hasText: "מתחיל" }).click();
  await page.getByRole("button", { name: "בנה מסלול" }).click();
  await page.waitForURL(/\/courses\/[^/]+\/plan$/);

  await expect(page.getByText(/המפתח של YouTube נדחה \(referrerNotAllowed\)/)).toBeVisible();
});
