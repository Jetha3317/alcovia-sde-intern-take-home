"""FAQ search: small keyword matcher with the data-quality rules applied first."""
import re

STOP = set("""a an the is are was were be do does did can could i we you my our your me to of for in on at
and or how what when where why who which it this that there with about please tell get have has will should
would if as by from""".split())

SYNONYMS = {
    "move": "reschedule", "postpone": "reschedule", "shift": "reschedule", "rebook": "reschedule",
    "fee": "payment", "fees": "payment", "pay": "payment", "paying": "payment", "price": "payment",
    "cost": "payment", "instalment": "payment", "instalments": "payment", "installment": "payment",
    "holiday": "break", "holidays": "break", "vacation": "break", "christmas": "break",
    "hold": "pause", "absent": "miss", "skip": "miss", "missed": "miss", "teacher": "mentor",
    "certificate": "certificate", "download": "app", "install": "app",
}


GENERIC = {"programme", "program"}  # in nearly every entry, so a weak signal


def _stem(t):
    for suf in ("ing", "ed", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            t = t[: -len(suf)]
            break
    return t[:-1] if len(t) > 4 and t.endswith("e") else t


def tokens(text):
    out = []
    for t in re.findall(r"[a-z0-9]+", text.lower()):
        t = SYNONYMS.get(t, t)
        if t not in STOP:
            out.append(_stem(t))
    return out


def current_entries(faqs, role):
    """Drop entries the caller may not see, then keep only the newest entry for each
    repeated question (the dataset holds old and new policies side by side)."""
    visible = [f for f in faqs if f.get("audience") == "all" or (f.get("audience") == "internal" and role == "coach")]
    newest = {}
    for f in visible:
        key = " ".join(tokens(f["question"]))
        if key not in newest or f["updated_at"] > newest[key]["updated_at"]:
            newest[key] = f
    return list(newest.values())


def search(faqs, role, query, limit=3):
    q = set(tokens(query))
    scored = []
    for f in current_entries(faqs, role):
        qt, at = set(tokens(f["question"])), set(tokens(f["answer"]))
        weight = lambda ts: sum(2 if t in GENERIC else 3 for t in ts)  # noqa: E731
        score = weight(q & qt) + len(q & (at - qt)) + (2 if f["category"] in q else 0)
        if score:
            scored.append((score, f))
    if not scored:
        return []
    scored.sort(key=lambda x: (-x[0], x[1]["faq_id"]))
    best = scored[0][0]
    keep = [f for s, f in scored if s >= max(2, best / 2)][:limit]
    return [{k: f[k] for k in ("faq_id", "question", "answer", "updated_at")} for f in keep]
