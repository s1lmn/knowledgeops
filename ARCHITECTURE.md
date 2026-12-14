# Архитектура
```mermaid
flowchart LR
  UI[Web UI] --> API[FastAPI / signed local role]
  MCP[MCP stdio tools] --> Policy[Role boundary]
  API --> Policy
  Policy --> DB[(SQLite WAL / FTS5)]
  DB --> Search[Lexical + hashed vector ranking]
  Search --> Evidence[Extractive cited answer]
  Search -. optional .-> AI[Qwen CPU: marked draft]
  API --> Approval[Explicit approval / check version]
  Approval --> DB
```
**ADR-1.** Лёгкий SQLite+FTS5 профиль запускается без ключа и внешней базы. Кандидаты фильтруются по уровню доступа, состоянию документа и версии в обоих запросах БД. Лексическое пересечение по кандидатам FTS5 совмещено с хешированным вектором (не нейросетевые embeddings).
**ADR-2.** Модель не вызывает инструменты, получает только верхний разрешённый фрагмент. Черновик виден вместе с цитатой и не подменяет её.
**ADR-3.** Запись в тикет проходит optimistic locking и аудит; повтор approval не повторяет запись. MCP stdio использует локальную роль от оператора процесса.
