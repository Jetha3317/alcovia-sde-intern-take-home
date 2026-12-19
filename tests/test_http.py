"""Wire-level checks: real HTTP server, sample_calls.json replay, /tools quality."""
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

from alcovia.server import make_server
from alcovia.store import Store
from tests.helpers import DATA, ToolTest


class HttpTests(ToolTest):
    def setUp(self):
        super().setUp()
        self.srv = make_server(self.store, "127.0.0.1", 0)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def http(self, method, path, body=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_sample_calls_replay(self):
        samples = json.loads((DATA / "sample_calls.json").read_text())
        for s in samples:
            status, body = self.http("POST", f"/tools/{s['tool']}", s["request"])
            exp = s["response"]
            self.assertTrue(body["ok"], (s["tool"], body))
            if s["tool"] == "search_faqs":
                self.assertEqual(body["data"]["results"][0], exp["data"]["results"][0])
            elif s["tool"] in ("escalate_to_coach", "log_feedback"):
                key = "task" if s["tool"] == "escalate_to_coach" else "feedback"
                for k, v in exp["data"][key].items():
                    if not k.endswith("_id") or k in ("student_id", "coach_id"):
                        self.assertEqual(body["data"][key][k], v)
            else:
                self.assertEqual(body, exp, s["tool"])

    def test_tools_endpoint_is_complete_and_useful(self):
        status, body = self.http("GET", "/tools")
        names = [t["name"] for t in body["tools"]]
        self.assertEqual(names, ["list_students", "get_roadmap", "list_sessions", "get_progress", "search_faqs",
                                 "reschedule_session", "escalate_to_coach", "log_feedback"])
        for t in body["tools"]:
            self.assertGreater(len(t["description"]), 150, t["name"])
            self.assertIn("forbidden", t["description"])
            self.assertEqual(t["input_schema"]["type"], "object")
            self.assertFalse(t["input_schema"]["additionalProperties"])
            for p in t["input_schema"]["properties"].values():
                self.assertTrue(p.get("description") or p.get("enum"))

    def test_http_status_codes_and_error_shape(self):
        s, b = self.http("POST", "/tools/get_roadmap", {"caller_id": "P001", "role": "parent", "args": {"student_id": "ST002"}})
        self.assertEqual((s, b["ok"], b["error"]["code"]), (403, False, "forbidden"))
        self.assertTrue(b["error"]["message"])
        self.assertEqual(self.http("POST", "/tools/nope", {"caller_id": "P001", "role": "parent"})[0], 404)
        self.assertEqual(self.http("POST", "/tools/list_students", raw=b"{not json")[1]["error"]["code"], "invalid_request")
        self.assertEqual(self.http("POST", "/tools/list_students", raw=b"[]")[1]["error"]["code"], "invalid_request")
        self.assertEqual(self.http("GET", "/nothing")[0], 404)
        self.assertEqual(self.http("GET", "/tools/list_students")[0], 400)

    def test_missing_args_object_is_ok_for_list_students(self):
        s, b = self.http("POST", "/tools/list_students", {"caller_id": "P001", "role": "parent"})
        self.assertTrue(b["ok"])

    def test_reset_over_http(self):
        self.http("POST", "/tools/log_feedback", {"caller_id": "ST010", "role": "teen", "args": {"student_id": "ST010", "text": "x"}})
        self.assertEqual(len(self.log_lines()), 1)
        self.assertEqual(self.http("POST", "/reset")[1], {"ok": True, "data": {"reset": True}})
        self.assertEqual(self.log_lines(), [])
