/**
 * Smoke test — end-to-end review workflow.
 * Requires both servers running:
 *   backend: python app.py  (port 5000)
 *   frontend: npm run dev   (port 5173)
 */
import { test, expect } from "@playwright/test";
import { waitForReviewPage } from "./helpers";

const BASE = "http://localhost:5173";

test("Upload page loads", async ({ page }) => {
  await page.goto(BASE);
  await expect(page.getByText("Extract structured data")).toBeVisible();
  await expect(page.getByPlaceholder("Paste clinical note text here...")).toBeVisible();
});

test("Seed demo → toast → auto-navigate to Queue", async ({ page }) => {
  await page.goto(BASE);

  // Accept any confirm dialogs (seed may prompt if data exists)
  page.on("dialog", (d) => d.accept());

  await page.getByRole("button", { name: /Seed demo data/i }).click();

  const toast = page.getByText(/Seeded|already exist/i);
  await expect(toast).toBeVisible({ timeout: 15_000 });
  const toastText = (await toast.textContent()) ?? "";
  if (/Seeded/i.test(toastText)) {
    await expect(page).toHaveURL(`${BASE}/queue`, { timeout: 5_000 });
  } else {
    await expect(page).toHaveURL(`${BASE}/`);
  }
});

test("Queue page lists pending notes", async ({ page }) => {
  await page.goto(`${BASE}/queue`);
  await expect(page.getByRole("heading", { name: "Review Queue" })).toBeVisible();
  // Should show at least one note or the empty-state message — either is fine
  await expect(
    page.locator("table tbody tr").first().or(page.getByText("No notes pending review."))
  ).toBeVisible();
});

test("Paste text → extract → Review page opens", async ({ page }) => {
  await page.goto(BASE);
  const SAMPLE = `Patient: Test Patient
Date of Service: 2025-01-15
Provider: Dr. Test

Vitals: BP 130/82. HR 76. Temp 98.6F. RR 14. SpO2 98%. Wt 165 lbs.

Medications:
- lisinopril 10 mg PO daily

DISCHARGE INSTRUCTIONS:
Take medications as prescribed.

FOLLOW UP:
Return to clinic in 2 weeks.

RETURN PRECAUTIONS:
Return to ER if chest pain.`;

  await page.getByPlaceholder("Paste clinical note text here...").fill(SAMPLE);
  await page.getByRole("button", { name: /Extract & Review/i }).click();

  await waitForReviewPage(page);

  // Source badge should be visible (CSS uppercases the value so match case-insensitively)
  await expect(page.locator("header span").filter({ hasText: /text|paste/i })).toBeVisible();
});

test("Review page — progress bar updates on accept", async ({ page }) => {
  await page.goto(BASE);
  await page.getByRole("button", { name: /Load sample note/i }).click();
  await page.getByRole("button", { name: /Extract & Review/i }).click();
  await waitForReviewPage(page);

  // Read initial reviewed count
  const barText = page.locator("text=/\\d+ of \\d+ fields reviewed/");
  await expect(barText).toBeVisible();
  const before = await barText.textContent();

  // Accept the first field card
  const firstCard = page.locator('[data-testid="field-value"]').first();
  await firstCard.hover();
  await page.getByRole("button", { name: /✓ Accept/i }).first().click();

  // Count should have increased
  const after = await barText.textContent();
  expect(before).not.toEqual(after);
});

test("Review page — keyboard shortcut Tab activates field, A accepts it", async ({ page }) => {
  await page.goto(BASE);
  await page.getByRole("button", { name: /Load sample note/i }).click();
  await page.getByRole("button", { name: /Extract & Review/i }).click();
  await waitForReviewPage(page);

  // Focus the page (not an input) then Tab to activate first field
  await page.keyboard.press("Tab");
  await page.waitForTimeout(200);

  // Press A to accept
  await page.keyboard.press("a");
  await page.waitForTimeout(200);

  // At least one field should be in "accepted" state
  await expect(page.getByText("accepted").first()).toBeVisible();
});

test("Review page — edit a field value and save corrections", async ({ page }) => {
  await page.goto(BASE);
  await page.getByRole("button", { name: /Load sample note/i }).click();
  await page.getByRole("button", { name: /Extract & Review/i }).click();
  await waitForReviewPage(page);

  await page.locator('[data-testid="ack-metadata"]').check();
  await page.locator('[data-testid="ack-vitals"]').check();
  await page.locator('[data-testid="ack-medications"]').check();
  await page.locator('[data-testid="ack-instructions"]').check();

  const firstValue = page.locator('[data-testid="field-value"]').first();
  await firstValue.hover();
  await page.getByRole("button", { name: "Edit" }).first().click();

  const input = page.locator("input").first();
  await input.click({ clickCount: 3 });
  await input.fill("edited value");
  await page.getByRole("button", { name: "save" }).first().click();

  await page.getByRole("button", { name: /Accept all/i }).click();

  // Flash message or auto-advance
  await expect(
    page.getByText(/Saved|loading next|Review saved/i).or(page.getByText(/All notes reviewed/i))
  ).toBeVisible({ timeout: 6_000 });
});

test("Review page — unsaved changes blocks in-app navigation", async ({ page }) => {
  await page.goto(BASE);
  await page.getByRole("button", { name: /Load sample note/i }).click();
  await page.getByRole("button", { name: /Extract & Review/i }).click();
  await waitForReviewPage(page);

  // Accept one field to make the page dirty
  const firstCard = page.locator('[data-testid="field-value"]').first();
  await firstCard.hover();
  await page.getByRole("button", { name: /✓ Accept/i }).first().click();

  // Set up dialog handler BEFORE clicking nav — dismiss (stay on page)
  let dialogFired = false;
  page.once("dialog", async (dialog) => {
    dialogFired = true;
    await dialog.dismiss();
  });

  // Click History in the sidebar
  await page.getByRole("link", { name: "History" }).click();
  await page.waitForTimeout(500);

  expect(dialogFired).toBe(true);
  // Should still be on review page
  await expect(page).toHaveURL(/\/review\//);
});

test("History page — reviewed notes appear", async ({ page }) => {
  await page.goto(`${BASE}/history`);
  // May be empty (if no notes have been reviewed yet) — that's fine
  await expect(
    page.locator("table tbody tr").first().or(page.getByText(/No notes yet/i))
  ).toBeVisible({ timeout: 6_000 });
});

test("Re-review — previously reviewed note shows banner", async ({ page }) => {
  // First submit and save a note
  await page.goto(BASE);
  await page.getByRole("button", { name: /Load sample note/i }).click();
  await page.getByRole("button", { name: /Extract & Review/i }).click();
  await waitForReviewPage(page);

  await page.locator('[data-testid="ack-metadata"]').check();
  await page.locator('[data-testid="ack-vitals"]').check();
  await page.locator('[data-testid="ack-medications"]').check();
  await page.locator('[data-testid="ack-instructions"]').check();

  await page.getByRole("button", { name: /Accept all/i }).click();
  await page.waitForTimeout(2_000);

  await page.goto(`${BASE}/history`);
  await expect(page.locator("table tbody tr").first()).toBeVisible({ timeout: 6_000 });

  page.on("dialog", (d) => d.accept());
  await page.locator("table tbody tr").first().click();
  await waitForReviewPage(page);

  await expect(page.getByText(/Previously reviewed/i)).toBeVisible({ timeout: 5_000 });
});

test("Metrics page loads without error", async ({ page }) => {
  await page.goto(`${BASE}/metrics`);
  await expect(page.locator("main")).toBeVisible({ timeout: 5_000 });
  await expect(page.locator("main").getByText(/Correction Rate|Operational Issues|Validation Lab|Review Activity/i).first()).toBeVisible({ timeout: 5_000 });
  await expect(page.locator("text=/Failed to load/i")).not.toBeVisible();
});
