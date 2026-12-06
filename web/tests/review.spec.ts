import { expect, test } from "@playwright/test";
import fs from "node:fs";

const END_25 = "JPM|consumer-ex-card-nonaccrual-loans|ending_balance|FY2025|USD_millions|0001628280-26-008131";
const ACC_25 = "0001628280-26-008131";

test("cited number opens its source cell and the same value is in the downloads", async ({ page }, info) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("4,673");

  // 1. open a cited number
  await page.getByRole("button", { name: /^4,673: Ending balance, FY2025/ }).first().click();
  const pane = info.project.name === "mobile" ? page.locator("dialog.evidence-dialog") : page.locator("aside.evidence-pane");
  await expect(pane).toBeVisible();
  await expect(pane).toContainText(ACC_25);
  await expect(pane).toContainText("Printed page 116");
  await expect(pane).toContainText("Nonaccrual loan activity");

  // 2. the captured source cell is highlighted inside the sandboxed evidence frame
  const frame = pane.frameLocator("iframe.ev-frame");
  await expect(frame.locator("td.ft-hit")).toContainText("4,673");
  await expect(frame.locator("body")).toContainText("116");
  expect(page.url()).toContain(encodeURIComponent(END_25).replace(/%7C/g, "%7C"));

  // 3. full evidence view: source identity
  await page.goto(`/evidence/?fact=${encodeURIComponent(END_25)}`);
  await expect(page.locator("dl.kv")).toContainText(ACC_25);
  await expect(page.locator("dl.kv")).toContainText("d832ede861119bc990b8d6c75d80124d11c542853a75e8eb0455ec54d859a94d");
  await expect(page.locator("dl.kv")).toContainText("https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231.htm");

  // 4. downloads carry the same value with the same source identity
  const [csvDl] = await Promise.all([page.waitForEvent("download"), page.locator('[data-export="facts.csv"]').click()]);
  const csv = fs.readFileSync(await csvDl.path(), "utf8");
  const row = csv.split("\n").find((l) => l.startsWith(END_25 + ","));
  expect(row).toBeTruthy();
  expect(row).toContain(",4673,reported,");
  expect(row).toContain(ACC_25);

  const [manDl] = await Promise.all([page.waitForEvent("download"), page.locator('[data-export="manifest.json"]').click()]);
  const manifest = JSON.parse(fs.readFileSync(await manDl.path(), "utf8"));
  const fact = manifest.facts.find((f: { key: string }) => f.key === END_25);
  expect(fact.value).toBe(4673);
  expect(fact.locator.printed_page).toBe(116);

  const [memoDl] = await Promise.all([page.waitForEvent("download"), page.locator('[data-export="memo.pdf"]').click()]);
  expect(fs.readFileSync(await memoDl.path()).subarray(0, 5).toString()).toBe("%PDF-");
  const [xlsxDl] = await Promise.all([page.waitForEvent("download"), page.locator('[data-export="tieout.xlsx"]').click()]);
  expect(fs.readFileSync(await xlsxDl.path()).subarray(0, 2).toString()).toBe("PK");
});

test("test mode surfaces failures beside the conflicting values and blocks exports", async ({ page }) => {
  await page.goto("/comparative/");
  await expect(page.locator(".comp-table")).toContainText("Match");
  await page.getByLabel(/Balanced comparative drift/).check();
  await expect(page.locator(".test-banner")).toContainText("TEST DATA");
  const sales = page.locator(".comp-table tr", { hasText: "Sales" });
  await expect(sales).toContainText("833");
  await expect(sales).toContainText("Break");
  await expect(page.locator(".tm-result")).toContainText("Observed failing: CV-1");

  await page.getByLabel(/Roll-forward break/).check();
  await expect(page.locator(".tm-result")).toContainText("Observed failing: RF-1, RF-2, RF-3");
  await page.getByRole("link", { name: "Roll-forward" }).click();
  const total = page.locator(".rf-table tr", { hasText: "Total reductions" });
  await expect(total).toContainText("Recomputed 3,789 vs published 3,759");

  await page.getByRole("link", { name: "Evidence & exports" }).click();
  await expect(page.locator("p.callout-fail")).toContainText("Exports are disabled in test mode");
  const status = await page.request.get("/api/exports/facts.csv?scenario=rollforward-break");
  expect(status.status()).toBe(409);
});

for (const view of ["/", "/rollforward/", "/comparative/", "/evidence/"]) {
  test(`visual capture ${view}`, async ({ page }, info) => {
    await page.goto(view === "/evidence/" ? `${view}?fact=${encodeURIComponent(END_25)}` : view);
    await expect(page.locator("main h1")).toBeVisible();
    if (view === "/evidence/") {
      await expect(page.frameLocator("iframe.ev-frame-lg").locator("td.ft-hit")).toBeVisible();
    }
    await page.waitForTimeout(400);
    const name = view === "/" ? "brief" : view.replaceAll("/", "");
    fs.mkdirSync("../docs/screenshots", { recursive: true });
    await page.screenshot({ path: `../docs/screenshots/${name}-${info.project.name}.png`, fullPage: true });
    if (view === "/evidence/") {
      // Full-page captures do not paint off-viewport iframes; capture the cited source cell frame on its own.
      const frame = page.locator("iframe.ev-frame-lg");
      await frame.scrollIntoViewIfNeeded();
      await frame.screenshot({ path: `../docs/screenshots/evidence-frame-${info.project.name}.png` });
    }
  });
}
