import assert from "node:assert/strict";
import path from "node:path";
const modules = process.env.PLAYWRIGHT_MODULES;
const { chromium } = await import(
  modules ? path.join(modules, "playwright/index.mjs") : "playwright"
);
const cloud = modules
  ? (await import(path.join(modules, "@sparticuz/chromium/build/index.js")))
      .default
  : null;
const browser = await chromium.launch(
  process.env.CHROMIUM_PATH
    ? {
        headless: true,
        executablePath: process.env.CHROMIUM_PATH,
        args: ["--disable-gpu", "--disable-dev-shm-usage"],
      }
    : cloud
      ? {
          args: cloud.args,
          executablePath: await cloud.executablePath(),
          headless: true,
        }
      : { headless: true },
);
const url = process.env.DEMO_URL || "http://127.0.0.1:8189/";
const out = process.env.SCREENSHOTS || "docs";
try {
  const page = await browser.newPage({
    viewport: { width: 1280, height: 840 },
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const snap = async (name, at) => {
    await page.locator(at).waitFor();
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: out + "/" + name });
  };
  const view = async (id) => {
    await page.locator("nav a[href='#" + id + "']").click();
    await page.locator("#" + id).waitFor();
  };
  await page.goto(url);
  await page.getByText("Доступ: guest").waitFor();
  await page.getByRole("button", { name: "Найти ответ" }).click();
  await page.getByText("Пробный период для нового пространства").waitFor();
  await page
    .locator("#response")
    .getByRole("button", { name: /Пробный доступ/ })
    .click();
  await page
    .locator("#citation")
    .getByText(/14 календарных дней/)
    .waitFor();
  await page
    .locator("#response")
    .getByText(/Похожий фрагмент/)
    .waitFor();
  await snap("01-answer.png", "#ask");
  await page.locator("#question").fill("Какой контрольный код QUARTZ-01?");
  await page.getByRole("button", { name: "Найти ответ" }).click();
  await page
    .getByText("В доступных документах нет достаточного подтверждения.", {
      exact: false,
    })
    .waitFor();
  await snap("02-refusal.png", "#ask");
  await view("library");
  await page.locator("#filter").fill("refund");
  await page.locator("#count").filter({ hasText: "1 из 35" }).waitFor();
  await page
    .getByRole("button", { name: "Версии: Возврат подписки", exact: true })
    .click();
  await page
    .locator("#versions")
    .getByText(/SHA-256/)
    .waitFor();
  await page.getByRole("button", { name: "Закрыть историю" }).click();
  await page.locator("#role").selectOption("operator");
  await page.getByRole("button", { name: "Сменить роль" }).click();
  await page.getByText("Доступ: operator").waitFor();
  await view("support");
  await page.getByRole("button", { name: "Загрузить тикеты" }).click();
  await page.getByRole("button", { name: "#2", exact: true }).click();
  await page.getByRole("button", { name: "Подготовить черновик" }).click();
  await page.getByText("Изменение на согласование", { exact: false }).waitFor();
  await snap("03-draft.png", "#ticket");
  await page.locator("#ticket details summary").click();
  const marker = await page.locator("#ticket details small").textContent();
  await page
    .locator("#qa textarea")
    .fill(
      "Возврат за неиспользованную подписку запрашивается в течение 70 календарных дней " +
        marker.match(/\[\d+\]/)[0],
    );
  await page.getByRole("button", { name: "Оценить по рубрике" }).click();
  await page
    .locator("#quality")
    .getByText(/Условия или числа/)
    .waitFor();
  await page.getByRole("button", { name: "Подтвердить", exact: true }).click();
  await page.getByText("Согласованный ответ:", { exact: false }).waitFor();
  await page
    .locator("#importTickets input")
    .setInputFiles("docs/import-ticket.csv");
  await page
    .getByRole("button", { name: "Импортировать", exact: true })
    .click();
  await page
    .locator("#ticket h3")
    .filter({ hasText: /#\d+ · Условия возврата/ })
    .waitFor();
  await page
    .locator("#importTickets input")
    .setInputFiles("docs/import-ticket.csv");
  await page
    .getByRole("button", { name: "Импортировать", exact: true })
    .click();
  await page
    .locator("#status")
    .filter({ hasText: /Файл уже загружен/ })
    .waitFor();
  await page.locator("#tickets").getByRole("button", { name: "Назад" }).click();
  await page
    .locator("#tickets")
    .getByRole("button", { name: "Дальше" })
    .click();
  await page
    .locator("#tickets button[title='Условия возврата']")
    .last()
    .click();
  await page
    .locator("#ticket h3")
    .filter({ hasText: /Условия возврата/ })
    .waitFor();
  await page.locator("#role").selectOption("lead");
  await page.getByRole("button", { name: "Сменить роль" }).click();
  await page.getByText("Доступ: lead").waitFor();
  await view("evaluations");
  await page.getByRole("button", { name: "Запустить оценку" }).click();
  await page.getByText("Оценка завершена: 60 сценариев.").waitFor();
  await snap("04-eval.png", "#evaluations");
  // Revise the policy while a draft is open. Do not send anything externally.
  await view("support");
  await page.locator("#loadTickets").click();
  await page.getByRole("button", { name: "#2", exact: true }).click();
  await page.getByRole("button", { name: "Подготовить черновик" }).click();
  await page
    .locator("#ticket summary")
    .filter({ hasText: /Основание: Возврат подписки/ })
    .waitFor();
  await view("library");
  await page
    .locator("#upload input[name=file]")
    .setInputFiles("docs/refund-v2.md");
  await page.locator("#upload input[name=slug]").fill("refund");
  await page.locator("#upload input[name=title]").fill("Возврат подписки");
  await page.locator("#upload select").selectOption("public");
  const revision = page.waitForResponse(
    (r) => r.url().endsWith("/documents") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Индексировать версию" }).click();
  assert.equal((await revision).ok(), true);
  await view("support");
  await page.getByRole("button", { name: "Подтвердить", exact: true }).click();
  await page.locator("#ticket .blocked").waitFor();
  await page
    .locator("#ticket")
    .evaluate((e) => e.scrollIntoView({ block: "center" }));
  await snap("06-stale-source.png", "#ticket");
  await page.getByRole("button", { name: "Подготовить черновик" }).click();
  await page
    .locator(".pending")
    .getByText(/Будет: .+3 календарных/)
    .waitFor();
  assert.equal(await page.locator("#ticket .blocked").count(), 0);
  await page.getByRole("button", { name: "Подтвердить", exact: true }).click();
  await page
    .locator("#ticket")
    .getByText(/Согласованный ответ: .+3 календарных/)
    .waitFor();
  await snap("07-revised.png", "#ticket");
  const mobile = await browser.newPage({
    viewport: { width: 375, height: 812 },
    isMobile: true,
    deviceScaleFactor: 1,
  });
  await mobile.goto(url);
  await mobile.getByText("Доступ: guest").waitFor();
  assert.equal(
    await mobile.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
    true,
  );
  await mobile.getByRole("button", { name: "Найти ответ" }).click();
  await mobile
    .locator("#response p")
    .filter({ hasText: "14 календарных" })
    .waitFor();
  await mobile.screenshot({ path: out + "/05-mobile.png" });
  await mobile.locator("#role").selectOption("lead");
  await mobile.getByRole("button", { name: "Сменить роль" }).click();
  await mobile.getByText("Доступ: lead").waitFor();
  for (const key of ["ask", "library", "support", "evaluations"]) {
    await mobile.locator("nav a[href='#" + key + "']").click();
    await mobile.locator("#" + key).waitFor();
    if (key === "support") {
      await mobile.locator("#loadTickets").click();
      await mobile.getByRole("button", { name: "#2", exact: true }).click();
      await mobile
        .getByRole("button", { name: "Подготовить черновик" })
        .click();
      await mobile.locator(".pending").waitFor();
      await mobile.getByRole("button", { name: "Отклонить" }).click();
      await mobile.locator(".pending").waitFor({ state: "detached" });
    }
    assert.equal(
      await mobile.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
      true,
      key,
    );
  }
  assert.deepEqual(errors, []);
  console.log(
    "PASS: query + citation, refusal, role switch, ticket approval, 60-case evaluation, CSV pagination, changed policy blocks stale draft, new approval, 375px mobile",
  );
} finally {
  await browser.close();
}
