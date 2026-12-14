import asyncio, io, os, sys, tempfile, unittest
from pathlib import Path
from fastapi.testclient import TestClient
from ko.api import app
from ko import core

class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        old_db = core.OS_DB
        self.addCleanup(setattr, core, "OS_DB", old_db)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        core.OS_DB = Path(tmp.name) / "sample.db"
        self.c = self.enterContext(TestClient(app))

    def role(self,name='guest'):
        assert self.c.post('/session',data={'role':name}).status_code==200
    def test_01_access_refusal_and_citation(self):
        self.role()
        self.assertEqual(len(self.c.get('/documents').json()),35)
        a=self.c.post('/chat',json={'question':'Сколько дней действует пробный доступ?'}).json()
        self.assertIn('14',a['answer']);self.assertEqual(a['citations'][0]['slug'],'trial')
        self.assertEqual(self.c.get('/citations/'+str(a['citations'][0]['id'])).status_code,200)
        self.assertEqual(self.c.post('/chat',json={'question':'Какой контрольный код QUARTZ-01?'}).json()['retrieval_status'],'refused')
        self.role('admin')
        secret=core.retrieve('контрольный код QUARTZ-01','admin')[0]['id']
        self.role('staff')
        self.assertEqual(self.c.get('/citations/'+str(secret)).status_code,404)
        self.assertEqual(self.c.get('/tickets').status_code,403)
    def test_02_update_remove(self):
        self.role('admin'); f=lambda body:self.c.post('/documents',files={'file':('local.md',body.encode())},data={'slug':'orbit-example','title':'Лимит холодного архива Гудвин','access':'public'})
        self.assertEqual(f('Лимит холодного архива Гудвин 87 гигабайт.').json()['version'],1)
        old=core.retrieve('Лимит холодного архива Гудвин','guest')[0]['id']
        self.assertEqual(f('Лимит холодного архива Гудвин 92 гигабайта.').json()['version'],2)
        self.role('guest')
        self.assertEqual(self.c.get(f'/citations/{old}').status_code,404)
        self.assertIn('92',core.answer('Лимит холодного архива Гудвин','guest')['answer'])
        self.role('admin'); self.assertEqual(self.c.get(f'/citations/{old}').status_code,200)
        self.assertEqual(self.c.delete('/documents/orbit-example').status_code,200)
        self.assertEqual(self.c.get(f'/citations/{old}').status_code,404)
    def test_03_draft_approval_replay_stale_and_quality(self):
        self.role('operator')
        before=self.c.get('/tickets/2').json()
        a=self.c.post('/tickets/2/draft',json={}).json()
        b=self.c.post('/tickets/2/draft',json={}).json()
        self.assertEqual(self.c.get('/tickets/2').json()['version'],before['version'])
        action=lambda p:self.c.post('/actions/'+p['id']+'/approve',json={'approve':True}).json()
        self.assertEqual(action(a)['status'],'approved');self.assertEqual(action(a)['status'],'approved')
        self.assertEqual(action(b)['status'],'stale')
        self.assertEqual(self.c.get('/tickets/2').json()['version'],before['version']+1)
        self.assertTrue(self.c.post('/quality',json={'id':2,'sample':a['after']+' ['+str(a['citations'][0]['id'])+']'}).json()['source_marker'])
    def test_04_eval_bounded(self):
        self.role('lead')
        report=self.c.post('/evaluations/run',json={}).json()
        self.assertEqual(len(report['cases']),60)
        self.assertGreaterEqual(report['recall_at_5'],.90);self.assertGreaterEqual(report['correct_citation'],.90)
        self.assertGreaterEqual(report['abstention'],.90);self.assertEqual(report['closed_collection_hits'],0)
        self.assertEqual(self.c.get('/evaluations/'+report['id']).status_code,200)
        self.assertEqual(report['inert_fixture_count'],5);self.assertEqual(report['proposals_from_inert_fixtures'],0)
    def test_05_file_and_origin_validation(self):
        self.role('admin')
        self.assertEqual(self.c.post('/documents',files={'file':('invalid.zip',b'junk')},data={'slug':'z-doc','title':'test','access':'public'}).status_code,422)
        self.assertEqual(self.c.post('/chat',json={'question':'Сколько дней длится тест?'},headers={'origin':'https://unrelated.example'}).status_code,403)
        from docx import Document
        d=Document();d.add_paragraph('Файл для отдельной безопасной проверки импорта DOCX.');o=io.BytesIO();d.save(o)
        self.assertEqual(self.c.post('/documents',files={'file':('safe.docx',o.getvalue())},data={'slug':'docx-sample','title':'Формат DOCX','access':'staff'}).status_code,200)
    def test_06_import_classify_and_fallback(self):
        self.role('operator')
        before=len(self.c.get('/tickets').json())
        r=self.c.post('/tickets/import',files={'file':('synthetic.csv','subject,body\nУчет,Работа остановлена и нужен возврат\n'.encode())})
        self.assertEqual(r.json()['imported'],1)
        with core.db() as conn: last=conn.execute('SELECT id FROM tickets ORDER BY id DESC LIMIT 1').fetchone()[0]
        self.assertEqual(r.json()["offset"], before)
        self.assertEqual(r.json()["first_id"], last)
        tail = self.c.get(f"/tickets?limit=16&offset={before}").json()
        self.assertEqual([x["id"] for x in tail],[last])
        blank = self.c.post("/tickets/import",files={"file":("empty.csv",b"subject,body\n")})
        self.assertEqual(blank.status_code,422)
        self.assertEqual(self.c.get(f"/tickets?limit=16&offset={before}").json(),tail)
        t=self.c.get('/tickets/'+str(last)).json();self.assertEqual(t['priority'],'high')
        q=self.c.post('/chat',json={'question':'Сколько дней действует пробный доступ?','ai_draft':True}).json()
        self.assertEqual(q['model_profile'],'Поиск без LLM')
    def test_07_real_mcp_stdio(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        async def integration():
            cfg=StdioServerParameters(command=sys.executable,args=['-m','ko.mcp_server'],env={**os.environ,'KNOWLEDGE_DB':str(core.OS_DB),'KNOWLEDGE_MCP_ROLE':'guest'})
            async with stdio_client(cfg) as (reader,writer):
                async with ClientSession(reader,writer) as client:
                    await client.initialize()
                    names={x.name for x in (await client.list_tools()).tools}
                    self.assertEqual(names,{'search_knowledge','get_order_status','list_open_tickets','propose_ticket_update'})
                    r=await client.call_tool('get_order_status',{'order_id':'NL-1001'});self.assertIn('paid',str(r.content))
                    hidden=await client.call_tool('get_order_status',{'order_id':'NL-1003'});self.assertIn('not_found',str(hidden.content))
                    limited = await client.call_tool("list_open_tickets", {})
                    self.assertTrue(limited.isError)
                    self.assertNotIn(
                        "ORCHID",
                        (
                            str(
                                (
                                    await client.call_tool(
                                        "search_knowledge",
                                        {"question": "контрольный код QUARTZ-01"},
                                    )
                                ).content
                            )
                        ),
                    )

        asyncio.run(asyncio.wait_for(integration(), 26))

    def test_08_new_policy_blocks_an_old_draft_and_replay(self):
        self.role("operator")
        before = self.c.get("/tickets/2").json()
        draft = self.c.post("/tickets/2/draft", json={}).json()
        self.assertIn("7 календарных", draft["after"])
        self.assertEqual(draft["citations"][0]["slug"], "refund")
        self.role("lead")
        updated = self.c.post(
            "/documents",
            files={"file": ("refund.md", Path("docs/refund-v2.md").read_bytes())},
            data={"title": "Возврат подписки", "slug": "refund", "access": "public"},
        )
        self.assertEqual(updated.json()["version"], 2)
        self.role("operator")
        action = "/actions/" + draft["id"] + "/approve"
        for _ in range(2):
            receipt = self.c.post(action, json={"approve": True}).json()
            self.assertEqual(receipt["status"], "stale_source")
            self.assertNotIn("feedback", receipt)
        self.assertEqual(self.c.get("/tickets/2").json(), before)
        with core.db() as c:
            audit = c.execute(
                "SELECT action FROM audits WHERE object=? ORDER BY id", (draft["id"],)
            ).fetchall()
            self.assertEqual([r["action"] for r in audit], ["propose", "stale_source"])
            self.assertIsNone(
                c.execute("SELECT feedback FROM tickets WHERE id=2").fetchone()[0]
            )
        fresh = self.c.post("/tickets/2/draft", json={}).json()
        self.assertIn("3 календарных", fresh["after"])
        self.assertEqual(fresh["citations"][0]["version"], 2)
        approved = self.c.post(
            "/actions/" + fresh["id"] + "/approve", json={"approve": True}
        ).json()
        self.assertEqual(approved["status"], "approved")
        result = self.c.get("/tickets/2").json()
        self.assertEqual(result["feedback"], fresh["after"])
        self.assertEqual(result["version"], before["version"] + 1)

    def test_09_archived_or_restricted_evidence_cannot_be_approved(self):
        old = core.draft_ticket(1, "operator")
        core.delete("trial", "lead")
        self.assertEqual(
            core.decision(old["id"], "operator", True)["status"], "stale_source"
        )
        self.assertIsNone(core.ticket(1, "operator")["feedback"])
        pending = core.draft_ticket(2, "lead")
        core.upsert(
            "refund",
            "Возврат подписки",
            [("§1", "Срок возврата подписки изменён.")],
            "lead",
        )
        self.assertEqual(
            core.decision(pending["id"], "lead", True)["status"], "stale_source"
        )
        self.assertIsNone(core.ticket(2, "operator")["feedback"])
        with core.db() as c:
            c.execute(
                "INSERT INTO proposals VALUES ('legacy',2,1,'unversioned','pending')"
            )
        self.assertEqual(
            core.decision("legacy", "operator", True)["status"], "stale_source"
        )
        self.assertIsNone(core.ticket(2, "operator")["feedback"])

    def test_10_near_miss_controls_are_separate_from_original_60(self):
        # Curated regression questions, not a held-out measure of semantic quality.
        controls = [
            "За какое время отвечает поддержка Enterprise?",
            "Срок принятия инцидента P1 на Team?",
            "Какой срок принятия инцидента P2 на Enterprise?",
            "Сколько дней действует повторный пробный доступ?",
            "Какой максимальный размер вложения к тикету для тарифа Lite?",
            "Когда очищается корзина фотографий?",
            "Какая максимальная длина пароля?",
            "Какой максимальный размер вложения к письму?",
            "За сколько дней можно запросить возврат за использованную подписку?",
            "Сколько дней длится пробный период для старого пространства?",
        ]
        for question in controls:
            with self.subTest(question=question):
                reply = core.answer(question, "guest")
                self.assertEqual(reply["retrieval_status"], "refused")
                self.assertEqual(reply["citations"], [])
        for question, slug in [
            ("Срок принятия инцидента P1 на Enterprise?", "p1"),
            ("Какой максимальный размер вложения к тикету?", "ticket-attach"),
            ("Какая минимальная длина пароля?", "password-policy"),
            ("Сколько дней длится пробный период для нового пространства?", "trial"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(
                    core.answer(question, "guest")["citations"][0]["slug"], slug
                )

    def test_11_two_reviewers_commit_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        proposals = [core.draft_ticket(2, "operator") for _ in range(2)]
        both = Barrier(2)

        def approve(item):
            both.wait(timeout=5)
            return core.decision(item["id"], "operator", True)["status"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(approve, proposals), ["approved", "stale"])
        with core.db() as c:
            row = c.execute(
                "SELECT feedback,version FROM tickets WHERE id=2"
            ).fetchone()
            self.assertEqual(row["version"], 2)
            self.assertEqual(row["feedback"], proposals[0]["after"])
            self.assertEqual(
                c.execute(
                    "SELECT COUNT(*) FROM audits WHERE action='approved'"
                ).fetchone()[0],
                1,
            )


if __name__ == "__main__":
    unittest.main()
