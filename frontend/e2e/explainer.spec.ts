/**
 * Explainer popover test — end-to-end contextual info feature.
 * Requires both servers running:
 *   backend: python app.py  (port 5000)
 *   frontend: npm run dev   (port 5173)
 */
import { test, expect } from "@playwright/test";
import { waitForReviewPage } from "./helpers";

const BASE = "http://localhost:5173";

test("Medication popover — info icon shows explanation and disclaimer", async ({ page }) => {
  await page.goto(BASE);

  const SAMPLE = `Patient: Test Patient
Date of Service: 2025-01-15
Provider: Dr. Test

Vitals: BP 130/82. HR 76. Temp 98.6F. RR 14. SpO2 98%. Wt 165 lbs.

Medications:
- metformin 500 mg PO BID PRN

DISCHARGE INSTRUCTIONS:
Take medications as prescribed.

FOLLOW UP:
Return to clinic in 2 weeks.`;

  await page.getByPlaceholder("Paste clinical note text here...").fill(SAMPLE);
  await page.getByRole("button", { name: /Extract & Review/i }).click();

  await waitForReviewPage(page);

  const infoIcon = page.getByRole("button", { name: /show explanation/i }).first();
  await expect(infoIcon).toBeVisible();

  await infoIcon.click();

  await expect(page.locator('[data-testid="popover"]').getByText("Metformin")).toBeVisible();
  await expect(page.getByText(/Informational only — not medical advice\./i)).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(page.locator('[data-testid="popover"]')).not.toBeVisible();
});
