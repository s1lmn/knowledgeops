import assert from "node:assert/strict";
import { chromium } from "playwright";

const url = new URL("../public-demo/index.html", import.meta.url).href;
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH || undefined,
});
try {
  for (const width of [1440, 375]) {
    const page = await browser.newPage({ viewport: { width, height: 930 } });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("request", (r) => {
      if (!r.url().startsWith("file:")) errors.push(r.url());
    });
    await page.goto(url);
    const action = async (name) => {
      await page
        .locator('[data-action="' + name + '"]')
        .click({ timeout: 2000 });
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        name,
      );
    };
    const mode = async (value) =>
      assert.equal(
        await page.locator("#status").getAttribute("data-mode"),
        value,
      );
    for (const lang of ["ru", "en"]) {
      if (lang === "en") await page.click("#lang");
      assert.equal(await page.locator("html").getAttribute("lang"), lang);
      await action("draft");
      await action("bank");
      await action("check");
      await mode("blocked");
      await action("return");
      await action("revise");
      assert.match(await page.locator("#draft mark").textContent(), /^7 /);
      assert.match(await page.locator("#excerpt mark").textContent(), /^3 /);
      await action("approve");
      await mode("blocked");
      await action("draft");
      await action("approve");
      await mode("saved");
      assert.equal(await page.locator("#history li").count(), 7);
      await action("other");
      await mode("blocked");
      await action("policy");
      await mode("saved");
      await page.locator("summary").click();
      await page.click("#reset");
      assert.equal(await page.locator("#version").textContent(), "v1");
      assert.equal(await page.locator("#history li").count(), 1);
    }
    await action("draft");
    await action("revise");
    await page.reload();
    assert.equal(await page.locator("#version").textContent(), "v1");
    assert.deepEqual(errors, []);
    await page.close();
  }
  console.log(
    "PASS: RU/EN · 1440/375 · unsupported request, draft, policy revision, stale block, approval, reset, no network",
  );
} finally {
  await browser.close();
}
