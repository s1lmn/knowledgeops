# KnowledgeOps · материалы для eloshkarev.ru

## RU

**Когда справка меняется посреди ответа**  
Оператор уже подготовил ответ о возврате за семь дней. Но в справке теперь три. Я сделал рабочее место поддержки, которое проверяет версию регламента при сохранении, показывает источник и оставляет решение человеку.

В тесте два сотрудника согласовали разные ответы на один тикет одновременно. Записался один. В другом испытании восемь загрузок одного CSV на два обращения создали ровно два тикета. Это результаты на вымышленных данных, не статистика внедрения.

**Кнопка:** Проверить смену срока  
**Подпись:** Два вопроса, без регистрации и внешней отправки. Интерактивный пример в браузере, не чат с моделью.

## EN

**What if the policy changes mid-reply?**  
An agent drafts a seven-day refund window. The policy now says three. I built a review desk that checks the policy version on save, shows the source and leaves the decision to a human.

In a controlled test, two competing approvals resulted in one saved decision. Eight simultaneous deliveries of one two-row CSV created exactly two tickets. These are synthetic test outcomes, not customer deployment metrics.

**Button:** Try the policy change  
**Caption:** Two questions, no sign-up or external messaging. An interactive browser example, not a live model.

## Technologies and regression check

FastAPI · SQLite FTS5 · MCP over stdio · browser UI. A DOCX upload with no extractable text returned 422 and left the active revision, its citation and a pending approval usable. Image-only documents are not OCR-indexed. [Regression test](../tests/test_handoff.py).

## Media

- Cover: [approval stopped](06-stale-source.png). Alt RU: «Черновик остановлен: срок в справке изменился». EN: “Approval blocked because the source changed.”
- [Updated ticket](07-revised.png) · [mobile](05-mobile.png) · [interactive preview](08-public-review.png) · [silent 28 s video](walkthrough.mp4).
- Publish only [the three static files](../public-demo/) together in their own directory. Do not expose the workbench, files, MCP or SQLite. Link the CTA to that directory after deployment.
- [Source and setup](https://github.com/s1lmn/knowledgeops) · [evidence](QA.md).
