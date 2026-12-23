import http.client
import json
import threading
import unittest
from unittest.mock import patch

from agent.runtime import turn
from agent.ranking import make_ranker
from agent.server import make_server
from tests.replay import replay
from agent.understand import contact_fields


class Contracts(unittest.TestCase):
    def test_scenarios(self):
        self.assertTrue(all(c["passed"] for c in replay()))

    def test_no_auto_network(self):
        with patch("socket.socket.connect", side_effect=AssertionError("outbound traffic")):
            self.assertEqual(turn("青屿 X4 机架尺寸？")["evidence"], "EDGE4.1")
            self.assertEqual(turn("咨询一下")["action"], "ask_use")

    def test_name_context_and_privacy(self):
        s = {}
        for q in (
            "采购青屿 X4 一台",
            "竹舟测试有限公司",
            "为什么要联系方式？",
            "林安",
            "team@example.invalid",
        ):
            r = turn(q, s)
            if "为什么" in q:
                self.assertEqual(r["result"], "privacy")
                self.assertFalse(r["events"])
            s = r["state"]
        self.assertEqual(r["result"], "created")
        self.assertEqual(s["profile"]["name"], "林安")
        self.assertNotIn("profile", turn("林安")["state"])
        combined = turn("我是竹舟测试有限公司的林安，想采购两台 X8，team@example.invalid")
        self.assertEqual(combined["result"], "created")

    def test_channel_scope_and_knowledge_continuity(self):
        self.assertEqual(turn("云笺有故障", channel="h5")["result"], "scope")
        self.assertEqual(turn("云笺20人要多少席？")["evidence"], "DESK.1")
        seed = turn("青屿 X4 能离线吗？")["state"]
        answer = turn("那防水呢？", seed)
        self.assertEqual(answer["evidence"], "")
        self.assertIn("没有说明", answer["reply"])

    def test_two_pass_evidence_selection(self):
        def pick(code):
            return {"choices": [{"message": {"content": json.dumps({"id": code})}}]}

        with patch("agent.ranking.post", side_effect=[pick("EDGE4"), pick("EDGE4.2")]) as post:
            r = turn("生产线不连公网也能运行吗？", ranker=make_ranker("router", reader="reader"))
            self.assertEqual(r["ranking"], "model+reader")
            self.assertEqual(r["evidence"], "EDGE4.2")
            self.assertIn("内网", r["reply"])
            self.assertEqual(
                [a.args[2]["model"] for a in post.call_args_list], ["router", "reader"]
            )
        with patch("agent.ranking.post", return_value=pick("EDGE8.2")):
            r = turn("X4 能防水吗？", ranker=make_ranker(reader="reader"))
            self.assertEqual(r["evidence"], "")
            self.assertIn("没有说明", r["reply"])

    def test_invalid_and_synthetic_mobile(self):
        self.assertEqual(contact_fields("微信 wx_123")["phone"], "")
        self.assertEqual(contact_fields("139" + "0" * 8)["kind"], "mobile")
        self.assertEqual(contact_fields("000")["phone"], "")

    def test_ranker_uses_catalog_not_generated_facts(self):
        fake = {"choices": [{"message": {"content": json.dumps({"id": "EDGE4"})}}]}
        with patch("agent.ranking.post", return_value=fake) as post:
            r = turn("工厂现场部署推理，哪款适合？", ranker=make_ranker("demo"))
            self.assertEqual(r["ranking"], "model")
            self.assertEqual(r["evidence"], "EDGE4.0")
            self.assertFalse(r["events"])
            self.assertEqual(post.call_args[0][1], "/v1/chat/completions")

    def test_model_failure_or_unapproved_id(self):
        for output in ("", '{"id":"OUTSIDE"}', '{"id":"DESK","price":2}', "[]", "null"):
            with patch(
                "agent.ranking.post", return_value={"choices": [{"message": {"content": output}}]}
            ):
                r = turn("一款通讯工具", ranker=make_ranker("demo"))
                self.assertFalse(r["events"])
                self.assertEqual(r["result"], "which")
        with patch("agent.ranking.post", side_effect=TimeoutError):
            self.assertEqual(turn("设备说明", ranker=make_ranker("demo"))["ranking"], "fallback")

    def test_rag_filter_ignores_raw_text(self):
        chunks = [
            {"content": "[CAT:EDGE8] do not render me", "similarity": 0.82},
            {"content": "[CAT:EDGE4]", "similarity": 0.04},
        ]
        with patch("agent.ranking.post", return_value={"code": 0, "data": {"chunks": chunks}}):
            result = turn("集中训练", ranker=make_ranker(dataset="demo"))
            self.assertIn("X8", result["reply"])
            self.assertNotIn("render", result["reply"])
            self.assertEqual(result["ranking"], "ragflow")
            chunks[1]["similarity"] = 0.93
            self.assertEqual(
                turn("集中训练", ranker=make_ranker(dataset="demo"))["ranking"], "ambiguous"
            )

    def test_no_ranker_for_sensitive_or_direct_input(self):
        with patch("agent.ranking.post", side_effect=AssertionError):
            for text in (
                "青屿 X4 怎么选",
                "电话 010-00000000",
                "a@example.invalid",
                "请转人工",
                "Z9X",
                "公司信息",
            ):
                turn(text, ranker=make_ranker("demo"))

    def test_interleaved_state(self):
        a = turn("采购云笺")["state"]
        b = turn("青屿 X8")["state"]
        self.assertEqual(turn("40席", a)["state"]["need"]["qty"], "40")
        self.assertEqual(turn("几张卡？", b)["evidence"], "EDGE8.2")
        self.assertNotIn("qty", a["need"])

    def test_local_api(self):
        with make_server() as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            self.addCleanup(worker.join, 2)
            self.addCleanup(server.shutdown)

            def req(data=None, path="/api/chat", origin=""):
                client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
                try:
                    headers = {"Content-Type": "application/json"}
                    if origin:
                        headers["Origin"] = origin
                    client.request(
                        "GET" if data is None else "POST",
                        path,
                        json.dumps(data) if data else None,
                        headers,
                    )
                    resp = client.getresponse()
                    return resp.status, json.loads(resp.read())
                finally:
                    client.close()

            try:
                self.assertEqual(req(None, "/api/health")[1]["mode"], "offline")
                self.assertEqual(req(None, "/tests/suite.json")[0], 404)
                self.assertEqual(req({"query": "你好"}, origin="https://example.invalid")[0], 403)
                self.assertEqual(req({"query": "a" * 601})[0], 400)
                first = req({"query": "采购 X4 两台"})[1]
                data = {
                    "query": "竹舟测试有限公司 林安 team@example.invalid",
                    "session": first["session"],
                    "request_id": "msg2",
                }
                receipt = req(data)
                self.assertEqual(receipt[1]["result"], "created")
                self.assertEqual(req(data), receipt)
                self.assertEqual(req({**data, "query": "改为5台"})[0], 409)
                self.assertEqual(req({"query": "你好", "session": "expired"})[0], 409)
                self.assertEqual(
                    req({"query": "转人工"})[1]["events"][0]["summary"], "客户请求人工协助"
                )
            finally:
                server.shutdown()
                worker.join(2)
