import { defineConfig, devices } from "@playwright/test";

// Golden-path browser test (`npm run test:e2e`): a real `agentline serve` on a throwaway data
// folder with a stand-in model API (e2e/fake_llm.py), so no AI, network or `claude` is needed.
// Needs `npm run build` (web/dist) and `uv sync --extra server` (the repo's .venv) first.
export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/global-setup.ts",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  retries: 0,
  workers: 1,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
