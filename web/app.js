"use strict";
const $ = (id) => document.getElementById(id);
const el = (tag, label, root) => {
  const n = document.createElement(tag);
  n.textContent = label;
  root?.append(n);
  return n;
};
const status = (s) => ($("status").textContent = s);
async function req(url, method = "GET", body, form = false) {
  const resp = await fetch(url, {
    method,
    headers: body && !form ? { "Content-Type": "application/json" } : {},
    body: body ? (form ? body : JSON.stringify(body)) : undefined,
  });
  const d = await resp.json();
  if (!resp.ok)
    throw Error(
      typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail),
    );
  return d;
}
const btn = (label, root, f) => {
  const b = el("button", label, root);
  b.type = "button";
  b.onclick = async () => {
    if (b.disabled) return;
    b.disabled = true;
    try {
      await f();
    } catch (e) {
      status(e.message);
    } finally {
      b.disabled = false;
    }
  };
  return b;
};
const onForm = (id, f) =>
  ($(id).onsubmit = async (e) => {
    e.preventDefault();
    const b = $(id).querySelector("button");
    if (b.disabled) return;
    b.disabled = true;
    try {
      await f(new FormData($(id)));
    } catch (e) {
      status(e.message);
    } finally {
      b.disabled = false;
    }
  });
const output = (name, value) => {
  const p = $(name);
  p.replaceChildren();
  el(
    "pre",
    typeof value === "string" ? value : JSON.stringify(value, null, 2),
    p,
  );
};
let currentRole = "guest",
  ticketRequest = 0;
const routes = {
  ask: "Поиск по документам",
  library: "База знаний",
  support: "Поддержка",
  evaluations: "Приёмка",
};
function showRoute() {
  const wanted = location.hash.slice(1);
  const nav = Array.from(document.querySelectorAll("nav a"));
  const active = nav.some((link) => !link.hidden && link.hash === "#" + wanted)
    ? wanted
    : "ask";
  for (const link of nav) {
    const key = link.hash.slice(1);
    $(key).hidden = key !== active;
    if (key === active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  document.querySelector("h1").textContent = routes[active];
  window.scrollTo(0, 0);
}
function filterDocs() {
  const term = $("filter").value.trim().toLocaleLowerCase("ru");
  const rows = $("documents").querySelectorAll("article");
  let found = 0;
  for (const row of rows) {
    row.hidden = !row.dataset.key.includes(term);
    if (!row.hidden) found++;
  }
  $("count").textContent = "Документы: " + found + " из " + rows.length;
}
$("filter").oninput = filterDocs;
async function init() {
  const s = await req("/session");
  currentRole = s.role;
  $("role").value = s.role;
  $("token").hidden = s.synthetic_demo;
  $("upload").hidden = !["lead", "admin"].includes(s.role);
  $("importTickets").hidden = !["operator", "lead", "admin"].includes(s.role);
  status("Доступ: " + s.role + (s.synthetic_demo ? " · учебная область" : ""));
  $("loadTickets").hidden = $("qa").hidden = $("importTickets").hidden;
  $("eval").hidden = $("upload").hidden;
  $("audit").hidden = s.role !== "admin";
  $("evaluations").hidden = $("eval").hidden;
  document.querySelector("a[href='#evaluations']").hidden = $("eval").hidden;
  $("support").hidden = $("loadTickets").hidden;
  document.querySelector("a[href='#support']").hidden = $("loadTickets").hidden;
  document.querySelector(".check").hidden = $("loadTickets").hidden;
  showRoute();
  window.addEventListener("hashchange", showRoute);
  for (const [label, query] of [
    [
      "Срок возврата",
      "За сколько дней можно запросить возврат за неиспользованную подписку?",
    ],
    ["Нет основания", "На тарифе Business, каков срок принятия инцидента P1?"],
    ["Пробный доступ", "Сколько дней действует пробный доступ?"],
  ]) {
    btn(label, $("tips"), () => {
      $("question").value = query;
      $("chat").requestSubmit();
    });
  }
  await refreshDocs();
}
async function refreshDocs() {
  const d = await req("/documents"),
    p = $("documents");
  p.replaceChildren();
  $("versions").replaceChildren();
  if (!d.length) el("p", "Документов пока нет.", p);
  for (const x of d) {
    const a = el(
      "article",
      x.title +
        " · v" +
        x.active_version +
        " · " +
        ["публичный", "внутренний", "закрытый"][x.access],
      p,
    );
    a.dataset.key = (x.title + " " + x.slug).toLocaleLowerCase("ru");
    const history = btn("Версии", a, async () => {
      const versions = await req("/documents/" + x.slug + "/versions"),
        panel = $("versions");
      panel.replaceChildren();
      const heading = el("h3", x.title + " · доступные версии", panel);
      for (const v of versions) {
        const row = el("article", "", panel);
        el(
          "strong",
          "v" + v.version + (v.current ? " · действующая" : " · история"),
          row,
        );
        el(
          "p",
          v.origin + " · " + new Date(v.created * 1000).toLocaleString("ru-RU"),
          row,
        );
        el("code", "SHA-256 " + v.hash, row);
      }
      btn("Закрыть историю", panel, () => {
        panel.replaceChildren();
        history.focus();
      });
      heading.tabIndex = -1;
      heading.focus();
    });
    history.setAttribute("aria-label", "Версии: " + x.title);
    if (["lead", "admin"].includes(currentRole)) {
      btn("Переиндексировать", a, async () => {
        await req("/documents/" + x.slug + "/reindex", "POST");
        status("Поисковый индекс обновлён без изменения документа.");
        await refreshDocs();
      });
      btn("Архивировать", a, async () => {
        if (confirm("Удалить из активной базы?")) {
          await req("/documents/" + x.slug, "DELETE");
          status("Источник убран из поиска.");
          await refreshDocs();
        }
      });
    }
  }
  filterDocs();
}
onForm("upload", async (f) => {
  const d = await req("/documents", "POST", f, true);
  status("Проиндексирована версия " + d.version);
  await refreshDocs();
});
onForm("chat", async (f) => {
  const p = $("response");
  p.replaceChildren();
  $("citation").replaceChildren();
  el("p", "Ищу в доступных источниках…", p);
  let a;
  try {
    a = await req("/chat", "POST", {
      question: f.get("question"),
      ai_draft: f.has("ai_draft"),
    });
  } catch (e) {
    p.replaceChildren();
    throw e;
  }
  p.replaceChildren();
  if (a.citations.length)
    el(
      "strong",
      "Похожий фрагмент. Проверьте тариф, срок и условия, прежде чем использовать его в ответе.",
      p,
    );
  el("p", a.answer, p);
  el("small", a.model_profile + " · " + a.elapsed_ms + " мс", p);
  if (a.draft) {
    el("strong", "Черновик модели, сверьте с цитатой", p);
    el("p", a.draft.draft, p);
  }
  a.citations.forEach((c) =>
    btn(c.title + " · " + c.locator + " · v" + c.version, p, async () => {
      const s = await req("/citations/" + c.id);
      const cited = $("citation");
      cited.replaceChildren();
      el("h3", s.title + " · " + s.locator + " · v" + s.version, cited);
      el("blockquote", s.body, cited);
    }),
  );
});
const pageSize = 16;
async function loadTickets(offset = 0) {
  const request = ++ticketRequest;
  const p = $("tickets"),
    tickets = await req(
      "/tickets?limit=" + (pageSize + 1) + "&offset=" + offset,
    );
  if (request !== ticketRequest) return;
  p.replaceChildren();
  $("ticket").replaceChildren();
  $("quality").replaceChildren();
  $("quality").className = "";
  if (offset > 0)
    btn("Назад", p, () => loadTickets(Math.max(0, offset - pageSize)));
  tickets.slice(0, pageSize).forEach((t) => {
    const button = btn("#" + t.id, p, () => showTicket(t.id));
    button.title = t.subject;
    button.dataset.ticket = String(t.id);
    button.setAttribute("aria-label", "#" + t.id);
    el("span", t.subject, button);
  });
  if (tickets.length > pageSize)
    btn("Дальше", p, () => loadTickets(offset + pageSize));
  if (!tickets.length) el("p", "Обращений пока нет.", p);
}
onForm("importTickets", async (f) => {
  const r = await req("/tickets/import", "POST", f, true);
  await loadTickets(Math.floor(r.offset / pageSize) * pageSize);
  await showTicket(r.first_id);
  status(
    (r.duplicate
      ? "Файл уже загружен, повторов нет."
      : "Импортировано тикетов: " + r.imported + ".") +
      " Открыт первый: #" +
      r.first_id,
  );
  $("importTickets").reset();
});
$("loadTickets").onclick = async () => {
  try {
    await loadTickets();
  } catch (e) {
    status(e.message);
  }
};
async function showTicket(id) {
  const serial = ++ticketRequest;
  const t = await req("/tickets/" + id),
    p = $("ticket");
  if (serial !== ticketRequest) return;
  p.replaceChildren();
  $("quality").replaceChildren();
  $("quality").className = "";
  const qa = $("qa").elements;
  if (qa.namedItem("id").value !== String(id))
    qa.namedItem("sample").value = "";
  $("tickets")
    .querySelectorAll("[data-ticket]")
    .forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset.ticket === String(id))),
    );

  $("qa").elements.namedItem("id").value = id;
  el("h3", "#" + id + " · " + t.subject, p);
  el("p", t.body, p);
  el(
    "p",
    "Версия " + t.version + " · " + (t.status === "open" ? "Открыт" : "Закрыт"),
    p,
  );
  if (t.feedback) el("p", "Согласованный ответ: " + t.feedback, p);
  btn("Подготовить черновик", p, async () => {
    p.querySelector(".pending")?.remove();
    const d = await req("/tickets/" + id + "/draft", "POST", {});
    if (serial !== ticketRequest) return;
    p.querySelectorAll(".saved, .blocked").forEach((item) => item.remove());
    status("Новый черновик. Сверьте его с версией документа.");
    const draft = el("div", "", p);
    draft.className = "pending";
    el(
      "p",
      "Категория: " +
        ({ billing: "Платежи", guide: "Справка", access: "Доступ" }[
          d.category
        ] || d.category) +
        " / " +
        (d.priority === "high" ? "высокий" : "обычный") +
        " · Изменение на согласование · " +
        d.reason,
      draft,
    );
    el(
      "small",
      "Сопоставьте вопрос с условиями документа. Цитата не гарантирует, что правило применимо.",
      draft,
    );
    el("p", "Было: " + (d.before || "нет"), draft);
    el("p", "Будет: " + d.after, draft);
    const source = d.citations[0];
    if (source) {
      const ref = el("details", "", draft);
      el(
        "summary",
        "Основание: " +
          source.title +
          " · " +
          source.locator +
          " · v" +
          source.version,
        ref,
      );
      el("p", source.body, ref);
      el("small", "Маркер для проверки качества: [" + source.id + "]", ref);
    } else
      el(
        "p",
        "У ответа нет подтверждающего источника. Нужна проверка оператором.",
        draft,
      );
    btn("Подтвердить", draft, async () => {
      const x = await req("/actions/" + d.id + "/approve", "POST", {
        approve: true,
      });
      if (serial !== ticketRequest) return;
      await showTicket(id);
      if (serial + 1 !== ticketRequest) return;
      const label =
        x.status === "approved"
          ? "Изменение сохранено."
          : x.status === "stale_source"
            ? "Источник изменился или больше недоступен. Черновик не сохранён в тикете. Сверьте новый регламент."
            : "Черновик устарел или уже обработан.";
      status(label);
      const receipt = el("p", label, p);
      receipt.setAttribute("role", "status");
      receipt.className = x.status === "approved" ? "saved" : "blocked";
    });

    btn("Отклонить", draft, async () => {
      await req("/actions/" + d.id + "/approve", "POST", { approve: false });
      draft.remove();
      status("Черновик отклонён.");
    });
  });
}
onForm("qa", async (f) => {
  const r = await req("/quality", "POST", {
    id: +f.get("id"),
    sample: f.get("sample"),
  });
  const p = $("quality");
  p.replaceChildren();
  const ok = r.category === "supported excerpt";
  p.className = ok ? "saved" : "blocked";
  el(
    "h3",
    ok
      ? "Совпадение найдено. Проверьте смысл вручную."
      : "Ответ требует проверки",
    p,
  );
  el(
    "p",
    r.source_marker
      ? "Ссылка ведёт к основному фрагменту."
      : "Нет ссылки на основной фрагмент.",
    p,
  );
  if (r.unknown_markers.length)
    el(
      "p",
      "Другие ссылки не подтверждены: " + r.unknown_markers.join(", "),
      p,
    );
  if (!r.required_step_present)
    el("p", "Проверьте обязательный шаг для этой категории.", p);
  if (r.check_conditions)
    el("p", "Условия или числа не подтверждены основным источником.", p);
  el("blockquote", r.evidence, p);
  el(
    "small",
    "Подсказка по совпадениям, не автоматическая оценка сотрудника.",
    p,
  );
});
$("eval").onclick = async () => {
  try {
    status("Выполняю замеры…");
    const r = await req("/evaluations/run", "POST", {});
    const { cases, ...summary } = r;
    const positives = cases.filter(
      (x) => x.kind === "answer" && x.split === "test",
    );
    const matched = positives.filter(
      (x) => x.slug === x.found[0] && x.expected_text_found,
    ).length;
    const unknown = cases.filter((x) => x.kind === "refuse");
    const p = $("scores");
    p.replaceChildren();
    el(
      "h3",
      matched +
        " из " +
        positives.length +
        " · верный первый источник и фрагмент",
      p,
    );
    el(
      "p",
      unknown.filter((x) => !x.grounded).length +
        " из " +
        unknown.length +
        " · отказы на посторонних вопросах. Это не проверка похожих условий.",
      p,
    );
    el(
      "p",
      "Попаданий из закрытой коллекции в тесте ролей: " +
        r.closed_collection_hits,
      p,
    );
    const extra = el("details", "", p);
    el("summary", "Метрики прогона", extra);
    el("pre", JSON.stringify(summary, null, 2), extra);
    const a = el("a", "Скачать JSON отчёт", $("scores"));
    a.href = "/evaluations/" + r.id;
    a.download = "knowledgeops-eval.json";
    status("Оценка завершена: " + cases.length + " сценариев.");
  } catch (e) {
    status(e.message);
  }
};
$("audit").onclick = async () => {
  try {
    output("scores", await req("/audit"));
  } catch (e) {
    status(e.message);
  }
};
init().catch((e) => status(e.message));
