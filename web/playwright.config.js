import { defineConfig } from "@playwright/test";

const PORT = process.env.E2E_PORT || "8765";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false, // one scripted server, one in-memory state
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: "off",
    // Locally the machine may ship its own Chromium; CI installs one with
    // `npx playwright install chromium`.
    launchOptions: process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {},
  },
  webServer: {
    command: "python tests/e2e_server.py",
    cwd: "../backend",
    url: `http://localhost:${PORT}/api/agents`,
    env: { E2E_PORT: PORT },
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
