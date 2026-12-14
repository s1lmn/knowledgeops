# Операционные команды
- Тесты API и реального MCP stdio: `python -m unittest discover -v`.
- Реальная команда MCP: `KNOWLEDGE_MCP_ROLE=guest python -m ko.mcp_server`. Разрешённые роли: guest, staff, operator. Публичная сеть не задействована.
- SQLite находится по `KNOWLEDGE_DB`; для независимой копии остановите приложение и сделайте SQLite backup либо скопируйте закрытую базу с файлами WAL. Для чистого демо используйте новый путь, старый не удаляйте.
- Для локального AI-черновика установите `python -m pip install -r requirements-llm.txt`. Скачайте файл `qwen2.5-0.5b-instruct-q4_k_m.gguf` из [официального репозитория Qwen](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) (Apache 2.0). Укажите каталог модели через `KNOWLEDGE_MODEL_DIR`; вес модели не входит в git. Выберите оператора и AI-черновик. На отсутствии модели/драйвера поиск остаётся доступным; загрузка автоматически не вызывается.
