"""Loads and normalises the dataset, holds mutable state, and owns the action log.

State = original data + replay of actions_log.jsonl, so a restart loses nothing
and /reset (truncate log, reload data) restores the original dataset.
"""
import json
import threading
from pathlib import Path

from .timeutil import iso_ist, parse_aware, parse_date


def _read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _clean_name(name):
    return " ".join(str(name).split()).title()


class Store:
    def __init__(self, data_dir, log_path):
        self.data_dir = Path(data_dir)
        self.log_path = Path(log_path)
        self.lock = threading.RLock()
        self.load()

    # ---- loading -------------------------------------------------------
    def load(self):
        d = self.data_dir
        self.now = parse_aware(_read(d / "meta.json")["now"])
        self.students = {}
        for s in _read(d / "students.json"):
            self.students[s["student_id"]] = {
                "student_id": s["student_id"],
                "name": _clean_name(s["name"]),
                "grade": s["grade"],
                "coach_id": s["coach_id"],
                "parent_ids": list(s["parent_ids"]),
                "status": s["status"],
            }  # phone / joined_on deliberately not loaded
        self.parent_students = {p["parent_id"]: set(p["student_ids"]) for p in _read(d / "parents.json")}
        self.coach_students = {c["coach_id"]: set(c["student_ids"]) for c in _read(d / "coaches.json")}
        self.roadmaps = {r["student_id"].strip().upper(): r for r in _read(d / "roadmaps.json")}

        self.sessions = {}
        for s in _read(d / "sessions.json"):
            if s["session_id"] in self.sessions:  # exact duplicate rows exist (S057)
                continue
            self.sessions[s["session_id"]] = {
                "session_id": s["session_id"],
                "student_id": s["student_id"].strip().upper(),
                "mentor_id": s["mentor_id"],
                "mentor_name": s["mentor_name"],
                "type": s["type"],
                "start": parse_aware(s["start"]),
                "duration_min": s["duration_min"],
                "status": s["status"],
                "summary": s.get("summary_for_family") or None,
            }  # internal_note deliberately not loaded: nothing here can leak it

        self.progress, self.data_issues = [], []
        for p in _read(d / "progress_logs.json"):
            try:
                day = parse_date(p["date"])
            except ValueError:
                self.data_issues.append(f"{p['log_id']}: unreadable date {p['date']!r}")
                continue
            self.progress.append({
                "log_id": p["log_id"],
                "student_id": p["student_id"].strip().upper(),
                "date": day,
                "text": p["text"],
            })
        self.faqs = _read(d / "faqs.json")

        self.actions = []
        self._replay()

    def _replay(self):
        if not self.log_path.exists():
            return
        for line in self.log_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                self._apply(json.loads(line))

    def _apply(self, rec):
        if rec["tool"] == "reschedule_session":
            self.sessions[rec["result"]["session_id"]]["start"] = parse_aware(rec["result"]["new_start"])
        self.actions.append(rec)

    # ---- mutation ------------------------------------------------------
    def record(self, tool, caller, args, result):
        """Append one successful action to the log and apply it to memory."""
        rec = {
            "action_id": f"A-{len(self.actions) + 1:04d}",
            "at": iso_ist(self.now),
            "tool": tool,
            "caller_id": caller.id,
            "role": caller.role,
            "args": args,
            "result": result,
        }
        with self.lock:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            self._apply(rec)
        return rec

    def reset(self):
        with self.lock:
            self.log_path.write_text("", encoding="utf-8")
            self.load()

    # ---- queries -------------------------------------------------------
    def actions_of(self, tool):
        return [a for a in self.actions if a["tool"] == tool]

    def reschedules_this_month(self, student_id):
        ym = (self.now.year, self.now.month)
        n = 0
        for a in self.actions_of("reschedule_session"):
            at = parse_aware(a["at"])
            if a["result"]["student_id"] == student_id and (at.year, at.month) == ym:
                n += 1
        return n
