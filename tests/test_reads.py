"""Data quality: every quirk found in the dataset has a test here."""
from tests.helpers import ToolTest


class ReadTests(ToolTest):
    # ---- students -------------------------------------------------------
    def test_messy_name_is_cleaned(self):
        s = self.ok("list_students", "P011", "parent")["students"][0]
        self.assertEqual(s["name"], "Aarav Khanna")      # was ' aarav khanna'

    def test_paused_student_is_visible_with_status(self):
        s = self.ok("list_students", "P013", "parent")["students"][0]
        self.assertEqual(s["status"], "paused")

    # ---- roadmap --------------------------------------------------------
    def test_new_joiner_has_no_roadmap(self):
        self.err("get_roadmap", "P015", "parent", "not_found", student_id="ST015")

    def test_roadmap_matches_sample_exactly_when_clean(self):
        d = self.ok("get_roadmap", "ST001", "teen", student_id="ST001")
        self.assertEqual(d["updated_at"], "2026-12-01")
        self.assertNotIn("data_warnings", d)
        self.assertEqual(len(d["goals"]), 2)

    def test_roadmap_conflicting_with_newer_progress_log_is_flagged(self):
        d = self.ok("get_roadmap", "P002", "parent", student_id="ST002")
        m = d["goals"][0]["milestones"][1]
        self.assertEqual(m["title"], "Build the first prototype")
        self.assertIn("data_warning", m)
        self.assertIn("L057", d["data_warnings"][0])
        # other milestones are untouched
        self.assertNotIn("data_warning", d["goals"][0]["milestones"][0])

    def test_overdue_milestones_are_marked(self):
        d = self.ok("get_roadmap", "C01", "coach", student_id="ST002")
        flat = {m["milestone_id"]: m for g in d["goals"] for m in g["milestones"]}
        for m in flat.values():
            if m["status"] != "done" and m["due_date"] < "2026-12-21":
                self.assertTrue(m.get("overdue"), m)
            else:
                self.assertNotIn("overdue", m)

    # ---- sessions -------------------------------------------------------
    def test_duplicate_session_row_appears_once(self):
        ids = [s["session_id"] for s in self.ok("list_sessions", "ST012", "teen", student_id="ST012")["sessions"]]
        self.assertEqual(ids.count("S057"), 1)

    def test_sorted_earliest_first_and_utc_normalised_to_ist(self):
        s = self.ok("list_sessions", "ST007", "teen", student_id="ST007")["sessions"]
        self.assertEqual([x["start"] for x in s], sorted(x["start"] for x in s))
        self.assertEqual(self.starts("ST007", "P008", "parent")["S007"], "2026-12-21T11:30:00+05:30")  # was 06:00Z

    def test_upcoming_excludes_stale_past_and_cancelled(self):
        self.assertNotIn("S006", self.starts("ST002", "P002", "parent", "upcoming"))   # 15 Dec, never marked done
        self.assertIn("S006", self.starts("ST002", "P002", "parent", "past"))
        self.assertNotIn("S009", self.starts("ST004", "P005", "parent", "upcoming"))   # cancelled, future
        self.assertNotIn("S009", self.starts("ST004", "P005", "parent", "past"))
        self.assertIn("S009", self.starts("ST004", "P005", "parent"))

    def test_session_starting_today_after_now_is_upcoming(self):
        self.assertIn("S007", self.starts("ST007", "P008", "parent", "upcoming"))   # 11:30 IST vs now 10:00 IST

    def test_stale_scheduled_session_carries_a_caveat(self):
        s = [x for x in self.ok("list_sessions", "P002", "parent", student_id="ST002", status="past")["sessions"]
             if x["session_id"] == "S006"][0]
        self.assertIn("note", s)

    def test_completed_utc_session_is_past(self):
        self.assertIn("S008", self.starts("ST010", "P010", "parent", "past"))
        self.assertNotIn("S008", self.starts("ST010", "P010", "parent", "upcoming"))

    def test_null_and_empty_summaries_are_null(self):
        s = {x["session_id"]: x for x in self.ok("list_sessions", "P009", "parent", student_id="ST009")["sessions"]}
        self.assertIsNone(s["S011"]["summary"])
        self.assertIsNone(s["S048"]["summary"])

    def test_session_inside_winter_break_is_flagged(self):
        s = self.ok("list_sessions", "P015", "parent", student_id="ST015")["sessions"][0]
        self.assertEqual(s["session_id"], "S068")
        self.assertIn("winter break", s["note"])

    def test_status_filter_validated(self):
        self.err("list_sessions", "ST001", "teen", "invalid_request", student_id="ST001", status="soon")

    # ---- progress -------------------------------------------------------
    def test_progress_dates_normalised_and_sorted(self):
        e = self.ok("get_progress", "C01", "coach", student_id="ST002")["entries"]
        self.assertEqual([x["date"] for x in e], sorted(x["date"] for x in e))
        self.assertIn("2026-12-17", [x["date"] for x in e])          # was 17/12/2026
        self.assertEqual(e[-1]["log_id"], "L057")

    def test_dd_mm_dates_read_as_day_first(self):
        e = self.ok("get_progress", "C02", "coach", student_id="ST006")["entries"]
        self.assertIn(("L023", "2026-12-07"), [(x["log_id"], x["date"]) for x in e])
        e = self.ok("get_progress", "C02", "coach", student_id="ST011")["entries"]
        self.assertIn(("L042", "2026-11-09"), [(x["log_id"], x["date"]) for x in e])

    def test_lowercase_student_id_in_log_is_attributed(self):
        ids = [x["log_id"] for x in self.ok("get_progress", "P003", "parent", student_id="ST003")["entries"]]
        self.assertIn("L010", ids)

    def test_progress_range_is_inclusive(self):
        e = self.ok("get_progress", "P012", "parent", student_id="ST012", **{"from": "2026-12-05", "to": "2026-12-10"})["entries"]
        self.assertEqual([x["log_id"] for x in e], ["L046", "L047"])
        e = self.ok("get_progress", "P012", "parent", student_id="ST012", **{"from": "2026-12-17"})["entries"]
        self.assertEqual([x["log_id"] for x in e], ["L048"])

    def test_progress_bad_ranges(self):
        self.err("get_progress", "P012", "parent", "invalid_request", student_id="ST012", **{"from": "yesterday"})
        self.err("get_progress", "P012", "parent", "invalid_request", student_id="ST012", **{"from": "2026-12-20", "to": "2026-12-01"})
        self.err("get_progress", "P012", "parent", "invalid_request", student_id="ST012", **{"to": "2026-02-30"})

    def test_empty_range_is_empty_not_an_error(self):
        self.assertEqual(self.ok("get_progress", "P012", "parent", student_id="ST012", **{"from": "2025-01-01", "to": "2025-02-01"})["entries"], [])

    # ---- multi-student callers -------------------------------------------
    def test_missing_student_id(self):
        self.err("get_roadmap", "P004", "parent", "needs_clarification")      # two children
        self.err("list_sessions", "C01", "coach", "needs_clarification")      # five students
        self.err("get_roadmap", "P001", "parent", "invalid_request")          # one child: still required
        self.err("get_roadmap", "P001", "parent", "not_found", student_id="ST999")

    # ---- FAQ -------------------------------------------------------------
    def test_sample_faq(self):
        r = self.ok("search_faqs", "ST004", "teen", query="how long is a mentor session")["results"]
        self.assertEqual(r[0]["faq_id"], "F004")

    def test_newest_policy_wins(self):
        for q in ("how do I reschedule a session", "can I move my session", "what is the refund policy", "I want my money back, refund"):
            ids = [r["faq_id"] for r in self.ok("search_faqs", "P001", "parent", query=q)["results"]]
            self.assertTrue(ids, q)
            self.assertFalse({"F002", "F003"} & set(ids), (q, ids))
        self.assertEqual(self.ok("search_faqs", "P001", "parent", query="how do I reschedule a session")["results"][0]["faq_id"], "F017")
        self.assertEqual(self.ok("search_faqs", "P001", "parent", query="refund policy")["results"][0]["faq_id"], "F018")

    def test_topics(self):
        cases = {"is there a winter break": "F016", "sibling discount": "F015", "can we pause the programme": "F011",
                 "when are workshops": "F009", "can I change my mentor": "F010", "what payment methods": "F014"}
        for q, fid in cases.items():
            self.assertEqual(self.ok("search_faqs", "P001", "parent", query=q)["results"][0]["faq_id"], fid, q)

    def test_unanswerable_query_returns_nothing_not_a_guess(self):
        for q in ("what is the weather in Jaipur", "xyzzy", "the and of"):
            d = self.ok("search_faqs", "P001", "parent", query=q)
            self.assertEqual(d["results"], [], q)
            self.assertIn("message", d)

    def test_empty_query_invalid(self):
        self.err("search_faqs", "P001", "parent", "invalid_request", query="  ")
        self.err("search_faqs", "P001", "parent", "invalid_request")
