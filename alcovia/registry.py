"""Tool catalogue: the text a model reads (GET /tools) plus the schemas used to validate calls."""
from . import tools

_SID = {"type": "string", "description": "Student id such as 'ST012'. Get it from list_students; never guess it."}
_ERRORS = (" Errors: forbidden = this caller may not access that student/session (do not retry with other ids); "
           "not_found = no such id; invalid_request = bad or missing argument, or the action breaks a programme rule "
           "(read the message, tell the user why, do not retry unchanged); "
           "needs_clarification = ask the user which student they mean.")


def _schema(props, required):
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


TOOLS = [
    {
        "name": "list_students",
        "description": (
            "List the students the current user is allowed to act for: the teen themself, a parent's children, or a "
            "coach's assigned students. Call this first whenever you need a student_id or the user mentions a child by "
            "name. Optionally filter by (part of) a name, case-insensitive. Returns student_id, name, grade, coach_id "
            "and status ('active' or 'paused'). It can never return students outside the caller's own scope, so an empty "
            "list means 'no such student for you'." + _ERRORS),
        "input_schema": _schema({"name": {"type": "string", "description": "Optional name or part of a name, e.g. 'Diya'."}}, []),
        "fn": tools.list_students,
    },
    {
        "name": "get_roadmap",
        "description": (
            "Get a student's roadmap: goals, each with milestones (status done / in_progress / not_started, and a due_date). "
            "Use for 'what is left?', 'what is due next?'. Milestones past their due date and not done carry overdue=true. "
            "If a milestone has a data_warning, the roadmap conflicts with a newer progress entry: tell the user the status "
            "is unconfirmed rather than stating it as fact. not_found means the student has no roadmap yet (new joiner); "
            "say so, do not invent one." + _ERRORS),
        "input_schema": _schema({"student_id": _SID}, ["student_id"]),
        "fn": tools.get_roadmap,
    },
    {
        "name": "list_sessions",
        "description": (
            "List a student's mentor sessions sorted by start time (earliest first), with start in IST, mentor, status "
            "and a family-facing summary (null if none). status='upcoming' = scheduled and still in the future; "
            "'past' = already started; omit for all (including cancelled). A 'note' field means the record is doubtful "
            "(e.g. start time passed but never marked completed): repeat that caveat. Use the session_id from here when "
            "calling reschedule_session. Coach-only internal notes are never returned." + _ERRORS),
        "input_schema": _schema({"student_id": _SID,
                                 "status": {"type": "string", "enum": ["upcoming", "past"],
                                            "description": "Optional filter. Omit for all sessions."}}, ["student_id"]),
        "fn": tools.list_sessions,
    },
    {
        "name": "get_progress",
        "description": (
            "Get dated progress-log entries for a student, earliest first. Optional 'from' and 'to' (YYYY-MM-DD, both "
            "inclusive) limit the range. Use for 'how is X doing?'. An empty entries list means nothing was logged in that "
            "range; it is not evidence of good or bad progress." + _ERRORS),
        "input_schema": _schema({"student_id": _SID,
                                 "from": {"type": "string", "description": "Optional start date, YYYY-MM-DD, inclusive."},
                                 "to": {"type": "string", "description": "Optional end date, YYYY-MM-DD, inclusive."}},
                                ["student_id"]),
        "fn": tools.get_progress,
    },
    {
        "name": "search_faqs",
        "description": (
            "Search programme FAQs (rescheduling rules, session length, refunds, payments, winter break, pausing, "
            "workshops, support hours...). Returns the most relevant current entries, best first, already filtered to what "
            "this caller may see, with superseded policies removed. Answer only from the returned text. If results are "
            "empty the FAQs do not cover it: say so and offer escalate_to_coach; do not answer from memory. Needs no "
            "student_id." + _ERRORS),
        "input_schema": _schema({"query": {"type": "string", "description": "The question in plain words, e.g. 'how long is a mentor session'."}}, ["query"]),
        "fn": tools.search_faqs,
    },
    {
        "name": "reschedule_session",
        "description": (
            "ACTION: moves one scheduled session to a new time. Only call after the user has clearly asked for a specific "
            "new date and time; ask if they gave only a vague time. Rules enforced by the tool: session must be scheduled "
            "and at least 12 hours away, new time at least 12 hours away, no sessions 30 Dec-3 Jan, no clash with the "
            "student's or mentor's other sessions, max 3 reschedules per student per month, not for paused students. "
            "new_datetime is ISO 8601 with offset, e.g. 2026-12-28T17:30:00+05:30 (no offset = IST). On success returns "
            "the updated session; confirm the new time to the user. On invalid_request relay the reason and, where "
            "sensible, suggest escalate_to_coach. Never retry a refused move with different ids." + _ERRORS),
        "input_schema": _schema({"session_id": {"type": "string", "description": "Session id such as 'S005', from list_sessions."},
                                 "new_datetime": {"type": "string", "description": "New start, ISO 8601 with time, e.g. '2026-12-28T17:30:00+05:30'."}},
                                ["session_id", "new_datetime"]),
        "fn": tools.reschedule_session,
    },
    {
        "name": "escalate_to_coach",
        "description": (
            "ACTION: creates a task for the student's coach for anything the assistant cannot or should not do itself "
            "(change of mentor, a reschedule the rules refuse, a worry about progress, a pause request, a sensitive issue). "
            "Nothing is sent to anyone; the coach sees the task. reason is a short snake_case label such as "
            "mentor_change, schedule_conflict, progress_concern, pause_request, complaint, other. summary must stand alone: "
            "who, what happened, what the user wants, any preferences (max 2000 chars). Call once per issue, only when the "
            "user wants it passed on." + _ERRORS),
        "input_schema": _schema({"student_id": _SID,
                                 "reason": {"type": "string", "description": "Short label, e.g. 'mentor_change'."},
                                 "summary": {"type": "string", "description": "Self-contained description for the coach."}},
                                ["student_id", "reason", "summary"]),
        "fn": tools.escalate_to_coach,
    },
    {
        "name": "log_feedback",
        "description": (
            "ACTION: records feedback or a complaint about the programme, a session or a workshop, for the team to read. "
            "Use when the user wants to give feedback, not when they need something fixed (use escalate_to_coach for that). "
            "text is the user's own words (max 2000 chars). Nothing is sent to anyone." + _ERRORS),
        "input_schema": _schema({"student_id": _SID,
                                 "text": {"type": "string", "description": "The feedback, in the user's words."}},
                                ["student_id", "text"]),
        "fn": tools.log_feedback,
    },
]
BY_NAME = {t["name"]: t for t in TOOLS}
