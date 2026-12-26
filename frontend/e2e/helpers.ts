import { expect, Page } from "@playwright/test";

export async function waitForReviewPage(page: Page) {
  await expect(page).toHaveURL(/\/review\/\d+/, { timeout: 15_000 });
  await expect(page.getByText("Reviewer", { exact: true })).toBeVisible({ timeout: 10_000 });
}
