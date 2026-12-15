"""Regression cases for the support desk; each has its own synthetic SQLite database."""
import asyncio
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from ko import core
from ko.api import app


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, core, "OS_DB", core.OS_DB)
        root = self.enterContext(tempfile.TemporaryDirectory())
        core.OS_DB = Path(root) / "handoff.sqlite"
        self.client = self.enterContext(TestClient(app))
        self.role("operator")

    def role(self, value):
        self.assertEqual(self.client.post("/session", data={"role": value}).status_code, 200)

    def upload(self, content):
        return self.client.post("/tickets/import", files={"file": ("inbox.csv", content)})

    def test_batch_is_atomic_and_exact_replay_opens_original(self):
        data = Path("docs/import-ticket.csv").read_bytes()
        first = self.upload(data).json()
        self.assertEqual(first["imported"], 1)
        self.assertFalse(first["duplicate"])
        self.assertEqual(self.upload(b"subject,body\nextra,question\n").status_code, 200)
        again = self.upload(data).json()
        self.assertEqual(again["first_id"], first["first_id"])
        self.assertEqual(again["offset"], first["offset"])
        self.assertTrue(again["duplicate"])
        self.assertEqual(again["imported"], 0)
        for malformed in [
            b"subject,body\nA,ok\nB,body,lost\n",
            b"subject,body,body\nA,first,second\n",
            b'subject,body\nA,"broken\n',
            b"subject,body\nA,\xff\n",
        ]:
            self.assertEqual(self.upload(malformed).status_code, 422)
        with core.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], 102)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM ticket_batches").fetchone()[0], 2)

    def test_empty_docx_cannot_replace_the_active_policy(self):
        from docx import Document

        draft = self.client.post("/tickets/2/draft", json={}).json()
        source = draft["citations"][0]
        self.assertEqual(source["slug"], "refund")
        self.role("admin")
        history = self.client.get("/documents/refund/versions").json()
        file = io.BytesIO()
        Document().save(file)
        response = self.client.post(
            "/documents",
            data={"slug": "refund", "title": "Replacement", "access": "staff"},
            files={"file": ("empty.docx", file.getvalue())},
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"], "В файле нет извлекаемого текста. Загрузите TXT, Markdown или PDF с текстовым слоем.")
        self.assertEqual(self.client.get("/documents/refund/versions").json(), history)
        self.role("operator")
        self.assertEqual(self.client.get(f"/citations/{source['id']}").json()["body"], source["body"])
        result = self.client.post(f"/actions/{draft['id']}/approve", json={"approve": True})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["status"], "approved")

    def test_long_import_is_handed_to_operator_instead_of_truncated(self):
        content = "subject,body\nСрок," + "Запрос возврата подписки. " * 22 + "Уже использована.\n"
        key = self.upload(content.encode()).json()["first_id"]
        draft = self.client.post(f"/tickets/{key}/draft", json={})
        self.assertEqual(draft.status_code, 200)
        self.assertEqual(draft.json()["citations"], [])
        self.assertIn("вручную", draft.json()["after"])
        check = self.client.post("/quality", json={"id":key, "sample":"Возврат за 7 дней [3]"})
        self.assertEqual(check.status_code, 200)
        self.assertFalse(check.json()["has_sources"])
        self.assertTrue(check.json()["check_conditions"])

    def test_reindex_preserves_chunks_version_and_pending_evidence(self):
        self.role("admin")
        body = "Контрольные метки регистра. " * 95
        core.upsert("manual", "Локальный регламент", [("§1", body)], "staff")
        def chunks():
            with core.db() as c:
                return list(map(tuple, c.execute("""
                    SELECT id,version,body FROM chunks WHERE slug='manual' ORDER BY id
                """)))
        original = chunks()
        self.assertGreater(len(original), 1)
        source = core.history("manual", "admin")
        draft = core.draft_ticket(2, "operator")
        for _ in range(3):
            new = self.client.post("/documents/manual/reindex").json()
            self.assertEqual(new["hash"], source[0]["hash"])
            self.assertEqual(chunks(), original)
        self.assertEqual(source, core.history("manual", "admin"))
        self.assertEqual(self.client.post("/documents/refund/reindex").json()["version"], 1)
        self.assertEqual(core.decision(draft["id"], "operator", True)["status"], "approved")
        self.role("operator")
        self.assertEqual(self.client.post("/documents/manual/reindex").status_code, 403)

    def test_citation_alone_does_not_validate_a_contradictory_deadline(self):
        draft = core.draft_ticket(2, "operator")
        marker = draft["citations"][0]["id"]
        sample = draft["after"] + f" [{marker}]"
        def evaluate(text):
            return self.client.post("/quality", json={"id": 2, "sample":text}).json()
        self.assertEqual(evaluate(sample)["category"], "supported excerpt")
        wrong = evaluate(sample.replace("7 календарных", "70 календарных"))
        self.assertTrue(wrong["check_conditions"])
        self.assertNotEqual(wrong["category"], "supported excerpt")
        self.assertTrue(wrong["human_review_required"])
        self.assertEqual(evaluate(sample+" [9000]")["unknown_markers"], [9000])

    def test_operator_mcp_can_only_prepare_then_policy_changes(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def propose():
            config = StdioServerParameters(
                command=sys.executable,
                args=["-m", "ko.mcp_server"],
                env={**os.environ, "KNOWLEDGE_DB":str(core.OS_DB), "KNOWLEDGE_MCP_ROLE":"operator"},
            )
            async with stdio_client(config) as (read, write):
                async with ClientSession(read, write) as mcp:
                    await mcp.initialize()
                    names = {tool.name for tool in (await mcp.list_tools()).tools}
                    self.assertNotIn("approve", names)
                    result = await mcp.call_tool(
                        "propose_ticket_update",
                        {"ticket_id":2, "feedback":"Сверить возврат по старой версии."},
                    )
                    self.assertFalse(result.isError)
                    receipt = result.structuredContent or json.loads(result.content[0].text)
                    self.assertEqual(receipt["status"], "pending")
                    return receipt["id"]

        before = core.ticket(2, "operator")
        key = asyncio.run(asyncio.wait_for(propose(), 26))
        self.assertEqual(core.ticket(2, "operator"), before)
        core.upsert("refund", "Возврат подписки", [("§2", "Правило обновлено.")], "public")
        receipt = self.client.post(f"/actions/{key}/approve", json={"approve": True})
        self.assertEqual(receipt.json()["status"], "stale_source")
        self.assertEqual(core.ticket(2, "operator"), before)
