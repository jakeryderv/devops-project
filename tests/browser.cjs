// Run against the seeded application. The catalog itself has no Node dependency.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

async function smoke() {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage({ viewport: { width: 1366, height: 900 } });
    page.setDefaultTimeout(10000);
    const base = process.env.BASE_URL || 'http://127.0.0.1:8000';
    await page.goto(base);
    await page.fill('#search', 'whisper');
    await page.getByRole('link', { name: 'whisper-tiny', exact: true }).click();
    await page.getByText('Compare with another model').click();
    await page.selectOption('[name=right]', { label: 'openai / whisper-base' });
    await page.click('form button');
    const panel = page.locator('[data-panel]:visible');
    await panel.getByText('7.54', { exact: false }).waitFor();
    await page.selectOption('[data-measure]', { index: 1 });
    await panel.getByText('17.15', { exact: false }).waitFor();
    await page.setViewportSize({ width: 390, height: 844 });
    for (const path of ['/', '/tasks', '/datasets', '/benchmarks?name=imagenet-1k']) {
      const response = await page.goto(base + path);
      assert.equal(response.status(), 200);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
    }
    console.log('Browser checks passed for live search, comparisons and mobile directories');
  } finally {
    await browser.close();
  }
}
smoke().catch(error => { console.error(error); process.exitCode = 1; });
