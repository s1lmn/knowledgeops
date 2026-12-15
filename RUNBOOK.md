# Операционные команды
- Тесты API и реального MCP stdio: `python -m unittest discover -v`.
- Реальная команда MCP: `KNOWLEDGE_MCP_ROLE=guest python -m ko.mcp_server`. Разрешённые роли: guest, staff, operator. Публичная сеть не задействована.
- SQLite находится по `KNOWLEDGE_DB`; для независимой копии остановите приложение и сделайте SQLite backup либо скопируйте закрытую базу с файлами WAL. Для чистого демо используйте новый путь, старый не удаляйте.
- Для локального AI-черновика установите `python -m pip install -r requirements-llm.txt`. Скачайте файл `qwen2.5-0.5b-instruct-q4_k_m.gguf` из [официального репозитория Qwen](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) (Apache 2.0). Укажите каталог модели через `KNOWLEDGE_MODEL_DIR`; вес модели не входит в git. Выберите оператора и AI-черновик. На отсутствии модели/драйвера поиск остаётся доступным; загрузка автоматически не вызывается.


### Повторяемый браузерный тест

Из корня репозитория с активированной средой Python 3.12 и установленным `requirements.txt`. Нужен также Node.js 22+ с npm. По умолчанию для веб-интерфейса используется порт 8189; сначала остановите другой экземпляр на нём. Скрипт изменяет только тестовые документы и обращения запущенного экземпляра, поэтому используйте отдельную базу. На Linux с готовыми системными зависимостями:

```sh
npm install --no-save --no-package-lock playwright@1.57.0
npx playwright install chromium
export KNOWLEDGE_DB="$(mktemp)"
python -m uvicorn ko.api:app --host 127.0.0.1 --port 8189 &
pid=$!
trap 'kill "$pid"' EXIT
for i in $(seq 1 50); do curl -fs http://127.0.0.1:8189/ >/dev/null && break; sleep .2; done
kill -0 "$pid" && SCREENSHOTS="$(mktemp -d)" node scripts/browser-smoke.mjs
```

Проверка изолированного примера без сервера: `node scripts/showcase.mjs`. Проверки извлечения фрагментов без браузера на собственных временных базах:

```sh
python -m scripts.evidence_probe
python -m scripts.check_questions
python -m scripts.check_questions --second
```

Сравните со [сводкой](docs/QA.md). Это повторы на уже известных примерах. Для оценки на новом материале сначала зафиксируйте отдельные вопросы с ожидаемыми источниками и фактами либо явным требованием отказа.
