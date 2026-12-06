import { defineConfig, devices } from "@playwright/test";

const PORT = Number(process.env.FT_PORT ?? 8765);
const baseURL = process.env.FT_BASE_URL ?? `http://127.0.0.1:${PORT}`;

export default defineConfig({
  testDir: "./tests",
  timeout: 45_000,
  fullyParallel: false,
  reporter: [["list"]],
  use: { baseURL, acceptDownloads: true, trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
  webServer: process.env.FT_BASE_URL
    ? undefined
    : {
        command: `../.venv/bin/filingtrace serve --port ${PORT}`,
        url: `${baseURL}/api/health`,
        reuseExistingServer: true,
        timeout: 60_000,
      },
});
