"""All authorisation lives here. Tools never decide who may see what themselves."""
import re

from .errors import clarify, forbidden, invalid, not_found

ROLES = ("teen", "parent", "coach")
_STUDENT_ID = re.compile(r"^ST\d{3}$")


class Caller:
    def __init__(self, id, role, student_ids):
        self.id, self.role, self.student_ids = id, role, student_ids


def authenticate(store, caller_id, role) -> Caller:
    """Identity must exist AND match the role; the set of students is fail-closed:
    a link only counts if both sides of the data agree on it."""
    s = store.students
    if role == "teen" and caller_id in s:
        ids = [caller_id]
    elif role == "parent" and caller_id in store.parent_students:
        ids = [sid for sid in sorted(store.parent_students[caller_id])
               if sid in s and caller_id in s[sid]["parent_ids"]]
    elif role == "coach" and caller_id in store.coach_students:
        ids = [sid for sid in sorted(store.coach_students[caller_id])
               if sid in s and s[sid]["coach_id"] == caller_id]
    else:
        raise forbidden("Unknown caller, or caller_id does not belong to the stated role.")
    return Caller(caller_id, role, ids)


def authorize_student(store, caller, student_id):
    """Return the student record if this caller may act for them, else raise."""
    if student_id not in store.students:
        raise not_found(f"No student with id {student_id}.")
    if student_id not in caller.student_ids:
        raise forbidden("You are not allowed to access this student.")
    return store.students[student_id]


def resolve_student(store, caller, args):
    """Turn args['student_id'] into an authorised student record."""
    sid = args.get("student_id")
    if sid is None:
        if len(caller.student_ids) > 1:
            who = ", ".join(f"{i} ({store.students[i]['name']})" for i in caller.student_ids)
            raise clarify(f"student_id is required and you act for several students: {who}. Ask which one.")
        raise invalid("student_id is required.")
    sid = sid.strip().upper()
    if not _STUDENT_ID.match(sid):
        raise invalid("student_id must look like 'ST012'. Use list_students to find it.")
    return authorize_student(store, caller, sid)
