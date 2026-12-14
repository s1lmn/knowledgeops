# KnowledgeOps

Ассистент поддержки с проверяемыми цитатами. Задайте вопрос по вымышленному Northline Cloud, откройте фрагмент источника, переключите тестовую роль, затем согласуйте черновик ответа в локальном тикете. Без отправки сообщений и без платных API.

![Поиск с источником](docs/01-answer.png)

## Запуск
```sh
docker compose up --build
```
Откройте [127.0.0.1:8000](http://127.0.0.1:8000/) или используйте Python 3.12:
```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn ko.api:app --host 127.0.0.1 --port 8000
```

1. В режиме «Гость» спросите, сколько действует пробный доступ. Откройте цитату.
2. Спросите «Какой контрольный код QUARTZ-01?» — закрытый источник не попадёт в ответ.
3. Переключите тестовую роль на «Оператор». Откройте тикет 2, подготовьте черновик и подтвердите его. Проверьте, что обновилась версия.
4. Под ролью «Руководитель» запустите 60 сценариев и скачайте отчёт.

[Подтверждённая приёмка](docs/QA.md) · [Модель и MCP](RUNBOOK.md) · [Границы](LIMITATIONS.md) · [Демо](DEMO.md)

## English
A local reference implementation of access-aware retrieval, grounded support drafts, manual approval and stdio MCP. Defaults to extractive retrieval without an LLM. The optional CPU model produces a separately marked draft; the cited excerpt stays authoritative.
