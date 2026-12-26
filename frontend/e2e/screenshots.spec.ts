/**
 * Screenshot capture for README.
 * Run with: npx playwright test e2e/screenshots.spec.ts
 * Both servers must be running.
 */
import { test, expect } from "@playwright/test";
import { fileURLToPath } from "url";
import path from "path";
import { waitForReviewPage } from "./helpers";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const OUT = path.resolve(__dirname, "../../docs/screenshots");
const BASE = "http://localhost:5173";

const SAMPLE_NOTE = `Patient: Eleanor Price
Date: 2025-03-04
Doctor: Dr. Jason Liu

O:
BP 102/64
HR: 96
T 99.3 F
Resp 18
SpO2 97% RA
Wt 146 lb

Current Medications:
1. Albuterol inhaler 2 puffs q6h PRN wheezing
2. Azithromycin 250 mg PO daily for 3 more days
3. Lisinopril 10 mg PO daily
4. Benzonatate 100 mg PO TID as needed for cough

A/P:
Encourage fluids and slow position changes. Continue nitrofurantoin 100 mg BID for 3 more days.
May use ondansetron 4 mg q8h PRN nausea.
RTC with PCP in 2-3 days if not improving.
Go to the ER for fainting, chest pain, worsening weakness, inability to keep fluids down.`;

test.describe("README screenshots", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("upload page", async ({ page }) => {
    await page.goto(BASE);
    await expect(page.getByPlaceholder("Paste clinical note text here...")).toBeVisible();
    await page.screenshot({ path: `${OUT}/upload.png`, fullPage: false });
  });

  test("queue page", async ({ page }) => {
    await page.goto(`${BASE}/queue`);
    await expect(page.getByRole("heading", { name: "Review Queue" })).toBeVisible();
    await page.screenshot({ path: `${OUT}/queue.png`, fullPage: false });
  });

  test("review page", async ({ page }) => {
    await page.goto(BASE);
    await page.getByPlaceholder("Paste clinical note text here...").fill(SAMPLE_NOTE);
    await page.getByRole("button", { name: /Extract & Review/i }).click();
    await waitForReviewPage(page);

    await page.keyboard.press("Tab");
    await page.waitForTimeout(200);

    await page.screenshot({ path: `${OUT}/review.png`, fullPage: false });
  });

  test("history page", async ({ page }) => {
    await page.goto(`${BASE}/history`);
    await expect(page.getByRole("heading", { name: "History" })).toBeVisible();
    await page.screenshot({ path: `${OUT}/history.png`, fullPage: false });
  });

  test("metrics page", async ({ page }) => {
    await page.goto(`${BASE}/metrics`);
    await expect(page.locator("main")).toBeVisible();
    await page.screenshot({ path: `${OUT}/metrics.png`, fullPage: false });
  });

  test("validation issue and showcase", async ({ page }) => {
    await page.goto(BASE);
    await page.getByPlaceholder("Paste clinical note text here...").fill(`Patient: Alex Rivera
Date of Service: 2026-04-02
Provider: Dr. Jordan Hale

Vitals:
BP: 128/76. HR: 80 bpm.

Medications:
- metformin 500 mg PO BID
- metformin 1000 mg PO nightly
- warfarin 2.5 mg PO daily
- hold lisinopril 10 mg PO daily

Follow up with clinic in 1 week.
`);
    await page.getByRole("button", { name: /Extract & Review/i }).click();
    await waitForReviewPage(page);
    await page.getByRole("button", { name: /^Issues/ }).click();
    await page.getByText("A02_DUPLICATE_MEDICATION_CONFLICT").waitFor({ timeout: 10_000 });
    await page.screenshot({ path: `${OUT}/review-issue.png`, fullPage: false });

    await page.goto(`${BASE}/metrics/drilldown?kind=issues&severity=warning&state=open`);
    await page.waitForTimeout(800);
    await page.screenshot({ path: `${OUT}/drilldown.png`, fullPage: false });

    await page.goto(`${BASE}/validation-lab`);
    await page.waitForTimeout(800);
    await page.screenshot({ path: `${OUT}/validation-lab.png`, fullPage: false });

    await page.goto(`${BASE}/showcase`);
    await page.getByRole("heading", { name: "Frozen 24-image printed-synthetic benchmark" }).waitFor();
    await page.screenshot({ path: `${OUT}/showcase.png`, fullPage: true });
  });
});
