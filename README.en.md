# KnowledgeOps · policy review for support teams

**[Interactive demo files](public-demo/).** Serve `public-demo/` locally or copy it to your static website. Uses synthetic data and resets on reload.

[Русский](README.md) · [Interactive example](public-demo/) · [28-second walkthrough](docs/walkthrough.mp4) · [Test evidence](docs/QA.md) · [Portfolio case](docs/site.md)

**The refund window changed from seven days to three while an agent was reviewing a ticket.** KnowledgeOps blocks the outdated draft. The agent can inspect the new citation, refresh the draft and decide whether to save it. Nothing is sent to a customer.

![Approval stopped after the source changed](docs/06-stale-source.png)

[Updated decision](docs/07-revised.png) · [Citation](docs/01-answer.png) · [Mobile search](docs/05-mobile.png)

## What the prototype proves

- **Conflicting approvals:** two reviewers tried to save different replies against the same ticket version. One committed. A transaction checks both the ticket and the primary source. [Tests](tests/test_knowledge.py)
- **Replay safety:** eight concurrent deliveries of a two-row CSV created two tickets and seven duplicate receipts, retained after restart. Deduplication is by file bytes, not customer identity. [Upgrade check](docs/upgrade.json)
- **Empty imports cannot overwrite policy:** uploads with no extractable text are rejected while the active version, citation and pending approval remain intact. [Regression test](tests/test_handoff.py)
- **Search limitations:** 26 of 28 answerable synthetic questions returned the expected first citation. In a separate blind round an interim build abstained on only 5 of 10 unsupported questions. The repeat after tuning reached 10 of 10 on those same questions, not an estimate of real-world accuracy. An agent must verify the rule. [Results with failures](docs/QA.md)

For a similar service desk the reusable pieces are role-based retrieval, document history, CSV handoff, human approval and local MCP tools. A real helpdesk deployment needs identity integration, a permissions matrix, escalation rules and a fresh evaluation on anonymized tickets. Northline Cloud and all records are fictional.

## Try it

**Browser-only scenario, RU/EN:** open [index.html](public-demo/index.html) from a local copy with its sibling files, or run `python -m http.server 8190 --bind 127.0.0.1 --directory public-demo` and visit [localhost](http://127.0.0.1:8190/). Choose EN, prepare a draft, change the deadline, try to approve it, refresh and check the new version. Reset clears the in-memory session. This example does not call an API or language model.

**Full local workbench, Russian UI:** Python 3.12, FastAPI, SQLite FTS5, feature hashing and local MCP over stdio. Run `docker compose up --build` or:
```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn ko.api:app --host 127.0.0.1 --port 8189
```
Open [the workbench](http://127.0.0.1:8189/). Use only synthetic data. Switchable roles are not production authentication. Do not expose this service publicly. No live helpdesk, outbound messaging or production accuracy claim. A separate local CPU model is optional and is not required by the workflow.

[Runbook](RUNBOOK.md) · [Limitations](LIMITATIONS.md) · [CI](https://github.com/s1lmn/knowledgeops/actions/workflows/ci.yml)
