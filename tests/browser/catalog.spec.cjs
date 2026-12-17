const { test, expect } = require("@playwright/test");
const { AxeBuilder } = require("@axe-core/playwright");

test("search and switch matching test splits", async ({ page }) => {
  await page.goto("/");
  await page.fill("#search", "whisper");
  await page.getByRole("link", { name: "whisper-tiny", exact: true }).click();
  await page.getByText("Compare with another model").click();
  await page.selectOption("[name=right]", { label: "openai / whisper-base" });
  await page.click("form button");
  const panel = page.locator("[data-panel]:visible");
  await expect(panel).toContainText("7.54");
  await page.selectOption("[data-measure]", { index: 1 });
  await expect(panel).toContainText("17.15");
});

test("mobile directory pages fit the viewport", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of [
    "/",
    "/tasks",
    "/datasets",
    "/benchmarks?name=imagenet-1k",
    "/compare",
    "/add",
  ]) {
    const response = await page.goto(path);
    expect(response.status(), path).toBe(200);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
      path,
    ).toBe(390);
  }
});

test("search is keyboard accessible and the catalog passes automated accessibility checks", async ({
  page,
}) => {
  await page.goto("/");
  const search = page.locator("#search");
  await search.focus();
  await search.pressSequentially("whisper");
  await search.press("Enter");
  await expect(
    page.getByRole("link", { name: "whisper-tiny", exact: true }),
  ).toBeVisible();
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(results.violations.map((v) => [v.id, v.nodes[0].target])).toEqual([]);
});
