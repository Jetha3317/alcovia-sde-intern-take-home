"""The eight tools. Each is fn(store, caller, args) -> data dict, raising ToolError.

Every tool resolves the student through access.resolve_student / authorize_student,
and never builds output from raw records (only whitelisted fields leave this file).
"""
import re
from datetime import timedelta

from . import faq
from .access import authorize_student, resolve_student
from .errors import forbidden, invalid, not_found
from .timeutil import IST, iso_ist, parse_aware, parse_date

MIN_NOTICE = timedelta(hours=12)       # FAQ F017 (newer than F002's 24h)
MAX_RESCHEDULES_PER_MONTH = 3          # FAQ F017 (newer than F002's 2)
_PENDING = ("pending", "not submitted", "not done", "not completed", "not started")


# ---------- read tools ---------------------------------------------------
def list_students(store, caller, args):
    q = (args.get("name") or "").lower().split()
    out = []
    for sid in caller.student_ids:
        s = store.students[sid]
        if all(t in s["name"].lower() for t in q):
            out.append({k: s[k] for k in ("student_id", "name", "grade", "coach_id", "status")})
    return {"students": out}


def get_roadmap(store, caller, args):
    student = resolve_student(store, caller, args)
    rm = store.roadmaps.get(student["student_id"])
    if rm is None:
        raise not_found(f"{student['name']} has no roadmap yet. Do not invent one.")
    warnings = []
    later_logs = [p for p in store.progress
                  if p["student_id"] == student["student_id"] and p["date"] > parse_date(rm["updated_at"])]
    goals = []
    for g in rm["goals"]:
        milestones = []
        for m in g["milestones"]:
            m = dict(m)
            if m["status"] != "done" and parse_date(m["due_date"]) < store.now.date():
                m["overdue"] = True
            for p in later_logs:
                if f"'{m['title'].lower()}'" in p["text"].lower() and any(w in p["text"].lower() for w in _PENDING) \
                        and m["status"] == "done":
                    m["data_warning"] = (f"Roadmap says done, but a progress entry on {p['date'].isoformat()} "
                                         f"({p['log_id']}) says it is still pending. Status unconfirmed; ask the coach.")
                    warnings.append(f"{m['milestone_id']}: {m['data_warning']}")
            milestones.append(m)
        goals.append({"goal_id": g["goal_id"], "title": g["title"], "milestones": milestones})
    data = {"student_id": student["student_id"], "updated_at": rm["updated_at"], "goals": goals}
    if warnings:
        data["data_warnings"] = warnings
    return data


def _session_view(store, s):
    v = {k: s[k] for k in ("session_id", "student_id", "type", "mentor_name")}
    v.update(start=iso_ist(s["start"]), duration_min=s["duration_min"], status=s["status"], summary=s["summary"])
    notes = []
    if s["status"] == "scheduled" and s["start"] <= store.now:
        notes.append("Start time has passed but the status was never updated; outcome unconfirmed.")
    local = s["start"].astimezone(IST)
    if s["status"] == "scheduled" and _in_winter_break(local):
        notes.append("Falls inside the winter break (30 Dec-3 Jan, no sessions); confirm with the coach.")
    if notes:
        v["note"] = " ".join(notes)
    return v


def list_sessions(store, caller, args):
    student = resolve_student(store, caller, args)
    status = args.get("status")
    rows = [s for s in store.sessions.values() if s["student_id"] == student["student_id"]]
    if status == "upcoming":
        rows = [s for s in rows if s["status"] == "scheduled" and s["start"] > store.now]
    elif status == "past":
        rows = [s for s in rows if s["start"] <= store.now]
    rows.sort(key=lambda s: (s["start"], s["session_id"]))
    return {"sessions": [_session_view(store, s) for s in rows]}


def _date_arg(args, key):
    v = args.get(key)
    if v is None:
        return None
    if not re.match(r"^\d{4}-\d{2}-\d{2}", v):
        raise invalid(f"'{key}' must be a date like 2026-12-21.")
    try:
        return parse_date(v[:10])
    except ValueError:
        raise invalid(f"'{key}' is not a real calendar date.")


def get_progress(store, caller, args):
    student = resolve_student(store, caller, args)
    lo, hi = _date_arg(args, "from"), _date_arg(args, "to")
    if lo and hi and lo > hi:
        raise invalid("'from' is after 'to'.")
    rows = [p for p in store.progress if p["student_id"] == student["student_id"]
            and (lo is None or p["date"] >= lo) and (hi is None or p["date"] <= hi)]
    rows.sort(key=lambda p: (p["date"], p["log_id"]))
    return {"entries": [{"log_id": p["log_id"], "student_id": p["student_id"],
                         "date": p["date"].isoformat(), "text": p["text"]} for p in rows]}


def search_faqs(store, caller, args):
    results = faq.search(store.faqs, caller.role, args["query"])
    data = {"results": results}
    if not results:
        data["message"] = "No FAQ entry answers this. Do not guess; offer escalate_to_coach."
    return data


# ---------- action tools -------------------------------------------------
def _in_winter_break(local):
    return (local.month == 12 and local.day >= 30) or (local.month == 1 and local.day <= 3)


def reschedule_session(store, caller, args):
    with store.lock:
        s = store.sessions.get(args["session_id"].strip().upper())
        if s is None:
            raise not_found("No session with that id.")
        student = authorize_student(store, caller, s["student_id"])
        if student["status"] != "active":
            raise invalid("This student's programme is paused; sessions cannot be moved. Ask the coach.")
        if s["status"] != "scheduled":
            raise invalid(f"Only scheduled sessions can be moved; this one is {s['status']}.")
        if s["start"] <= store.now:
            raise invalid("This session's start time has already passed.")
        if s["start"] - store.now < MIN_NOTICE:
            raise invalid("Rescheduling needs at least 12 hours' notice; this session starts too soon. "
                          "Offer escalate_to_coach instead.")
        try:
            new = parse_aware(args["new_datetime"], require_time=True)
        except (ValueError, TypeError):
            raise invalid("new_datetime must be ISO 8601 with a time, e.g. 2026-12-28T17:30:00+05:30 "
                          "(no offset means IST).")
        if new == s["start"]:
            raise invalid("The session is already at that time.")
        if new - store.now < MIN_NOTICE:
            raise invalid("The new time must be at least 12 hours from now.")
        if _in_winter_break(new.astimezone(IST)):
            raise invalid("No sessions run from 30 December to 3 January (winter break). Pick another date.")
        end = new + timedelta(minutes=s["duration_min"])
        for o in store.sessions.values():
            if o is s or o["status"] != "scheduled":
                continue
            if o["start"] < end and new < o["start"] + timedelta(minutes=o["duration_min"]):
                if o["student_id"] == s["student_id"]:
                    raise invalid("The student already has another session at that time.")
                if o["mentor_id"] == s["mentor_id"]:
                    raise invalid("The mentor is not available at that time. Pick another time.")
        if store.reschedules_this_month(s["student_id"]) >= MAX_RESCHEDULES_PER_MONTH:
            raise invalid("This student has already used 3 reschedules this month (limit per FAQ F017). "
                          "Offer escalate_to_coach.")
        result = {"session_id": s["session_id"], "student_id": s["student_id"],
                  "old_start": iso_ist(s["start"]), "new_start": iso_ist(new)}
        store.record("reschedule_session", caller,
                     {"session_id": s["session_id"], "new_datetime": args["new_datetime"]}, result)
        return {"session": _session_view(store, s)}


def _text(args, key, limit):
    v = args[key].strip()
    if not v:
        raise invalid(f"'{key}' must not be empty.")
    if len(v) > limit:
        raise invalid(f"'{key}' is too long (max {limit} characters).")
    return v


def escalate_to_coach(store, caller, args):
    student = resolve_student(store, caller, args)
    reason = re.sub(r"\s+", "_", _text(args, "reason", 60).lower())
    summary = _text(args, "summary", 2000)
    with store.lock:
        key = {"student_id": student["student_id"], "reason": reason, "summary": summary}
        for a in store.actions_of("escalate_to_coach"):  # an identical retry must not double-task a coach
            if a["caller_id"] == caller.id and a["args"] == key:
                return {"task": a["result"]["task"]}
        task = {"task_id": f"T-{len(store.actions_of('escalate_to_coach')) + 1:04d}",
                "student_id": student["student_id"], "coach_id": student["coach_id"], "reason": reason}
        store.record("escalate_to_coach", caller, key, {"task": task})
        return {"task": task}


def log_feedback(store, caller, args):
    student = resolve_student(store, caller, args)
    text = _text(args, "text", 2000)
    with store.lock:
        key = {"student_id": student["student_id"], "text": text}
        for a in store.actions_of("log_feedback"):
            if a["caller_id"] == caller.id and a["args"] == key:
                return {"feedback": a["result"]["feedback"]}
        fb = {"feedback_id": f"FB-{len(store.actions_of('log_feedback')) + 1:04d}",
              "student_id": student["student_id"]}
        store.record("log_feedback", caller, key, {"feedback": fb})
        return {"feedback": fb}
