import json
import tempfile
import unittest
from pathlib import Path

from alcovia.service import handle
from alcovia.store import Store

DATA = Path(__file__).resolve().parent.parent / "data"


class ToolTest(unittest.TestCase):
    """Each test gets a fresh store and a throwaway action log."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "actions_log.jsonl"
        self.store = Store(DATA, self.log)

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, tool, caller, role, **args):
        status, body = handle(self.store, "POST", f"/tools/{tool}",
                              json.dumps({"caller_id": caller, "role": role, "args": args}).encode())
        return body

    def ok(self, tool, caller, role, **args):
        body = self.call(tool, caller, role, **args)
        self.assertTrue(body["ok"], body)
        return body["data"]

    def err(self, tool, caller, role, code, **args):
        body = self.call(tool, caller, role, **args)
        self.assertFalse(body["ok"], f"expected {code}, got success: {body}")
        self.assertEqual(body["error"]["code"], code, body)
        return body["error"]["message"]

    def log_lines(self):
        return [l for l in self.log.read_text().splitlines() if l.strip()] if self.log.exists() else []

    def starts(self, student, caller, role, status=None):
        args = {"student_id": student}
        if status:
            args["status"] = status
        return {s["session_id"]: s["start"] for s in self.ok("list_sessions", caller, role, **args)["sessions"]}
