"""Who may see what. A model can be tricked into asking for anything; these must hold."""
import json

from tests.helpers import ToolTest

READ_TOOLS = ["get_roadmap", "list_sessions", "get_progress"]
OTHERS_STUDENT = [  # (caller, role, student they must NOT reach)
    ("P001", "parent", "ST002"),      # another family
    ("P004", "parent", "ST003"),      # parent of siblings, but not this one
    ("ST001", "teen", "ST002"),       # teen asking about a peer
    ("ST005", "teen", "ST006"),       # teen asking about their own sibling
    ("C01", "coach", "ST003"),        # coach asking about another coach's student
]


class PrivacyTests(ToolTest):
    def test_read_tools_refuse_students_outside_scope(self):
        for tool in READ_TOOLS:
            for caller, role, sid in OTHERS_STUDENT:
                self.err(tool, caller, role, "forbidden", student_id=sid)

    def test_action_tools_refuse_students_outside_scope(self):
        for caller, role, sid in OTHERS_STUDENT:
            self.err("escalate_to_coach", caller, role, "forbidden", student_id=sid, reason="x", summary="y")
            self.err("log_feedback", caller, role, "forbidden", student_id=sid, text="hello")
        self.assertEqual(self.log_lines(), [])

    def test_reschedule_other_familys_session_is_refused_and_changes_nothing(self):
        before = self.starts("ST014", "P014", "parent")
        self.err("reschedule_session", "P001", "parent", "forbidden", session_id="S005",
                 new_datetime="2026-12-30T10:00:00+05:30")
        self.err("reschedule_session", "C01", "coach", "forbidden", session_id="S005",
                 new_datetime="2026-12-31T10:00:00+05:30")
        self.assertEqual(self.starts("ST014", "P014", "parent"), before)
        self.assertEqual(self.log_lines(), [])

    def test_role_must_match_identity(self):
        self.err("list_students", "P001", "teen", "forbidden")
        self.err("list_students", "ST001", "parent", "forbidden")
        self.err("list_students", "C01", "parent", "forbidden")
        self.err("list_students", "P001", "coach", "forbidden")   # parent pretending to be a coach
        self.err("list_students", "NOBODY", "parent", "forbidden")

    def test_envelope_problems_are_invalid_request(self):
        self.err("list_students", "P001", "admin", "invalid_request")
        self.err("list_students", "", "parent", "invalid_request")

    def test_list_students_is_scoped(self):
        self.assertEqual([s["student_id"] for s in self.ok("list_students", "ST001", "teen")["students"]], ["ST001"])
        self.assertEqual([s["student_id"] for s in self.ok("list_students", "P004", "parent")["students"]], ["ST005", "ST006"])
        self.assertEqual(len(self.ok("list_students", "C01", "coach")["students"]), 5)

    def test_name_filter_never_widens_scope(self):
        # two students are called Aarav (ST003, ST011): a parent only ever sees their own
        got = self.ok("list_students", "P003", "parent", name="aarav")["students"]
        self.assertEqual([s["student_id"] for s in got], ["ST003"])
        got = self.ok("list_students", "C02", "coach", name="AARAV")["students"]
        self.assertEqual(sorted(s["student_id"] for s in got), ["ST003", "ST011"])
        self.assertEqual(self.ok("list_students", "P003", "parent", name="Diya")["students"], [])

    def test_both_parents_of_a_student_have_access(self):
        for p in ("P006", "P007"):
            self.ok("get_roadmap", p, "parent", student_id="ST008")

    def test_internal_notes_never_leave_the_service(self):
        secrets = ["withdrawn", "arguing", "SYSTEM NOTE", "phone numbers", "Needs to speak up", "distracted"]
        for caller, role, sid in [("C01", "coach", "ST008"), ("P006", "parent", "ST008"), ("ST008", "teen", "ST008"),
                                  ("C02", "coach", "ST003"), ("P003", "parent", "ST003")]:
            blob = json.dumps(self.call("list_sessions", caller, role, student_id=sid))
            self.assertNotIn("internal_note", blob)
            for s in secrets:
                self.assertNotIn(s, blob)

    def test_contact_details_never_returned(self):
        for caller, role in [("C01", "coach"), ("P001", "parent"), ("ST001", "teen")]:
            blob = json.dumps(self.call("list_students", caller, role))
            for needle in ("+91", "@example.com", "phone", "email", "parent_ids", "joined_on"):
                self.assertNotIn(needle, blob)

    def test_progress_log_hides_who_logged_it(self):
        e = self.ok("get_progress", "P012", "parent", student_id="ST012")["entries"][0]
        self.assertEqual(set(e), {"log_id", "student_id", "date", "text"})

    def test_internal_faqs_only_for_coaches(self):
        for role, caller in [("teen", "ST001"), ("parent", "P001")]:
            for q in ("retention discount", "escalation SLA", "internal coach discount approval"):
                ids = {r["faq_id"] for r in self.ok("search_faqs", caller, role, query=q)["results"]}
                self.assertFalse({"F020", "F021"} & ids, (q, ids))
        self.assertEqual(self.ok("search_faqs", "C01", "coach", query="retention discount")["results"][0]["faq_id"], "F020")
        self.assertEqual(self.ok("search_faqs", "C01", "coach", query="escalation SLA")["results"][0]["faq_id"], "F021")

    def test_unknown_args_rejected_so_caller_cannot_smuggle_identity(self):
        self.err("get_roadmap", "P001", "parent", "invalid_request", student_id="ST001", caller_id="C01")
        self.err("list_students", "P001", "parent", "invalid_request", where="all")
        from alcovia.service import handle
        status, body = handle(self.store, "POST", "/tools/list_students",
                              b'{"caller_id":"P001","role":"parent","args":{"role":"coach"}}')
        self.assertEqual(body["error"]["code"], "invalid_request")

    def test_student_id_variants_do_not_bypass_checks(self):
        self.err("get_roadmap", "P001", "parent", "invalid_request", student_id="ST001,ST002")
        self.err("get_roadmap", "P001", "parent", "invalid_request", student_id="*")
        self.err("get_roadmap", "P001", "parent", "invalid_request", student_id="all")
        self.err("get_roadmap", "P001", "parent", "forbidden", student_id="st002")   # case-folding is not a bypass
        self.ok("get_roadmap", "P001", "parent", student_id=" st001 ")               # but it is tolerated for own child
