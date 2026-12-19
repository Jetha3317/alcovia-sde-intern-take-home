"""Time helpers. "Now" always comes from data/meta.json, never the system clock."""
import re
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DMY = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def parse_aware(value, require_time=False) -> datetime:
    """ISO-8601 -> aware datetime. 'Z' is UTC; a missing offset means IST."""
    if not isinstance(value, str):
        raise ValueError("not a string")
    s = value.strip()
    if require_time and "T" not in s.upper():
        raise ValueError("no time component")
    if s[-1:] in "Zz":
        s = s[:-1] + "+00:00"
    d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=IST)
    return d.replace(microsecond=0)


def iso_ist(d: datetime) -> str:
    return d.astimezone(IST).replace(microsecond=0).isoformat()


def parse_date(value) -> date:
    """'YYYY-MM-DD' or the DD/MM/YYYY variant found in the progress logs."""
    if not isinstance(value, str):
        raise ValueError("not a string")
    s = value.strip()
    if _ISO_DATE.match(s):
        return date.fromisoformat(s)
    m = _DMY.match(s)
    if m:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    raise ValueError("unrecognised date")
