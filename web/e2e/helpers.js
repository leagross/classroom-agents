export const FAKE_KEY = "sk-ant-e2e-not-a-real-key";

/** Anything that reaches the real internet would make a test flaky: fail loudly instead. */
export async function blockExternal(page) {
  await page.route(/^https?:\/\/(?!localhost)/, (route) => route.abort());
}

/** Collects browser errors and failed API calls, to assert on at the end of a test. */
export function watchProblems(page) {
  const problems = [];
  page.on("pageerror", (e) => problems.push("pageerror: " + e.message));
  page.on("response", (r) => {
    if (!r.url().includes("/api/") || r.status() < 400) return;
    // "Who am I?" answers 401 for a visitor who has not signed in: expected, not a problem.
    if (r.status() === 401 && r.url().endsWith("/api/me")) return;
    problems.push(`${r.status()} ${r.url()}`);
  });
  return problems;
}

/** Enters the personal API key through the settings dialog, like a user. */
export async function enterApiKey(page) {
  await page.getByTitle("מפתח API אישי").click();
  await page.getByPlaceholder("sk-ant-...").fill(FAKE_KEY);
  await page.getByRole("button", { name: "שמור" }).click();
}
