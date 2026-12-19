# Alcovia tool layer

HTTP service exposing the eight assistant tools. Python 3.9+ standard library only: nothing to install.

## Run

```bash
python3 main.py                      # http://localhost:8000   (PORT=9000 python3 main.py to change)
python3 -m unittest discover -s tests -t .      # 72 tests, ~3 s
```
`GET /tools` · `POST /tools/<name>` · `POST /reset`. Every successful action is appended to `actions_log.jsonl`; state is rebuilt from that log on restart; `/reset` empties it.

## What I found in the data, and what I did

| Finding | Decision |
|---|---|
| `sessions.json` has an `internal_note` field with private coach-only content (including a family's money worries, and text addressed to an "assistant") | Never loaded into memory, so no tool can return it. Only `summary_for_family` leaves the service. Phones/emails are never loaded either. |
| Two FAQs for rescheduling (24h/2 per month vs 12h/3 per month) and for refunds | Newest `updated_at` per question wins; the old one is never returned. Reschedule rules use 12 h and 3/month. |
| FAQs F020/F021 are `internal` | Only coaches can retrieve them. |
| Duplicate session row (S057) | De-duplicated. |
| Session times mix `Z` (UTC) and `+05:30` | All parsed as instants, sorted correctly, and shown in IST. |
| S006 is "scheduled" but 15 Dec; S009 is cancelled | "Upcoming" = scheduled **and** start > now (`meta.json`). "Past" = start <= now. Stale S006 is past, flagged with a `note`, and cannot be rescheduled. Cancelled future sessions appear only in the unfiltered list. |
| Progress dates: `17/12/2026`; id `st003`; unsorted | Read day-first (the unambiguous `17/12` proves the convention), ids upper-cased, output ISO and sorted. |
| ST002 roadmap says "Build the first prototype" is done; a later log (L057) says it is still pending | Not resolved by guessing: the milestone gets a `data_warning` and the roadmap a `data_warnings` list. Overdue, not-done milestones get `overdue: true`. |
| ST015 (joined 14 Dec) has no roadmap | `not_found`, not an empty roadmap. |
| ST011 name is `" aarav khanna"`; two Aaravs exist | Names are cleaned. Name filters only ever search the caller's own students. |
| S068 (ST015) falls on 3 Jan, inside the winter break (F016) | Listed, with a `note`. |
| ST013 is paused | Readable; sessions cannot be moved. Escalating is still allowed. |

## Decisions and assumptions

- **Authorisation is in one file (`access.py`).** Identity must exist *and* match the role; a parent/coach link only counts if both files agree (fail closed). Unknown student id is `not_found`; a real one outside scope is `forbidden`. A multi-student caller omitting `student_id` gets `needs_clarification`; a single-student caller gets `invalid_request` (nothing is guessed). Unknown arguments are rejected, so `caller_id` can't be smuggled into `args`.
- **Reschedule** refuses (`invalid_request`, nothing written, nothing logged): not scheduled, already started, <12 h to the current start, new time <12 h away, winter break (30 Dec-3 Jan, judged in IST), clash with the student's or the mentor's other session (the message never says whose), a 4th reschedule in the calendar month of "now" (counted from the log; refusals don't count), paused student. A time without an offset means IST.
- **Escalate / feedback** are accepted for any authorised caller. An identical repeat from the same caller returns the original task/feedback instead of creating a duplicate (a model retrying shouldn't double-task a coach).
- **FAQ search** is keyword + light stemming/synonyms; it returns nothing (with a message) rather than the nearest guess.
- Coaches also do not get `internal_note`: the sample shape has no such field, and under-sharing is the safer reading.
- `GET /tools` returns `{"tools": [{name, description, input_schema}]}`. HTTP status mirrors the error code (400/403/404).

## Not done
No auth beyond the trusted `caller_id`/`role` the brief defines; no rate limiting; the monthly allowance is per calendar month of the fixed "now".
