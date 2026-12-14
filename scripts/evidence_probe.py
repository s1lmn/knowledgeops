"""Independent, fixed phrasing audit. No writes to an existing demo or any external service."""

import json
import os
import tempfile
from pathlib import Path


def main():
    with tempfile.TemporaryDirectory() as work:
        os.environ["KNOWLEDGE_DB"] = str(Path(work) / "probe.sqlite")
        from ko import core
        from ko.seed import RULES

        core.seed()
        keys = {rule.slug: rule.answer for rule in RULES}
        controls = {
            "За какое время поддержка отвечает на тарифе Team?": "support",
            "Как скоро примут инцидент P1 на плане Enterprise?": "p1",
            "Сколько символов составляет минимальная длина пароля пользователя?": "password-policy",
            "Пробный период нового пространства длится сколько календарных дней?": "trial",
            "В течение скольких дней можно запросить возврат неиспользованной подписки?": "refund",
            "Как долго действительна ссылка восстановления пароля?": "password",
            "Каков максимальный размер вложения в тикет?": "ticket-attach",
            "В какое время проводится плановое обслуживание?": "maintenance",
        }
        unrelated_conditions = [
            "На тарифе Business, каков срок принятия инцидента P1?",
            "Сколько минут по SLA принимают инцидент P3 на Enterprise?",
            "Подскажите, за какое время отвечает поддержка Pro?",
            "Какая верхняя граница длины пароля пользователя?",
            "Сколько символов разрешено в пароле максимум?",
            "На старом рабочем пространстве сколько длится пробный период?",
            "Если подпиской уже пользовались, сколько дней есть для возврата подписки?",
            "Срок действия ссылки для восстановления логина?",
            "Как долго действует пробный доступ после продления?",
            "Какого размера должно быть самое маленькое вложение к тикету?",
            "Сколько минут действительна ссылка для смены адреса почты?",
            "Какой максимальный размер вложения к сообщению в чате?",
        ]
        outcomes = []
        for query, expected in [
            *controls.items(),
            *((q, None) for q in unrelated_conditions),
        ]:
            reply = core.answer(query, "guest")
            top = next(iter(reply["citations"]), {}).get("slug")
            ok = (
                (top == expected and keys[expected].lower() in reply["answer"].lower())
                if expected
                else reply["retrieval_status"] == "refused"
            )
            outcomes.append(
                {
                    "question": query,
                    "expected_source": expected,
                    "top_source": top,
                    "ok": ok,
                    "excerpt": reply["answer"] if top else None,
                }
            )
        print(
            json.dumps(
                {
                    "profile": "extractive, synthetic; separate from 60-case and 10 development checks",
                    "matched_positive": sum(
                        x["ok"] for x in outcomes if x["expected_source"]
                    ),
                    "positive_total": len(controls),
                    "refused_near_miss": sum(
                        x["ok"] for x in outcomes if not x["expected_source"]
                    ),
                    "near_miss_total": len(unrelated_conditions),
                    "cases": outcomes,
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
