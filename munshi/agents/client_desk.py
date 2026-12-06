"""Client desk agent: writes the month's update to the client in plain words, with only the questions the client can
answer. The draft waits for a person to send it; agents never message a client on their own."""
from __future__ import annotations

from decimal import Decimal

from .common import CLIENT

NAME = "Client desk"


def facts(client, period, g3b, questions, calendar):
    cash = g3b["cash_payable"]
    total = sum(int(v) for v in cash.values())
    held = sum((Decimal(v) for v in g3b["held: not yet claimable"].values()), Decimal("0"))
    asks = [q for q in questions if q["audience"] == CLIENT and q["status"] in ("open", "info")]
    lines = [f"Client: {client['name']} (GSTIN {client['gstin']}). Month: {period}.",
             f"GST to pay for the month: Rs {total:,} (IGST {cash['igst']}, CGST {cash['cgst']}, SGST {cash['sgst']}).",
             f"Input credit held until suppliers file or correct their bills: Rs {held:,.2f}.",
             "Due dates: " + "; ".join(f"{d['what']} by {d['due']}" for d in calendar) + ".",
             "Questions for the client:"] + [f"- {q['title']}. {q['detail']}" for q in asks if q["mode"] != "info"] + \
            ["Notes:"] + [f"- {q['title']}" for q in asks if q["mode"] == "info"]
    return "\n".join(lines)


def letter(client, period, g3b, questions, calendar, llm=None):
    f = facts(client, period, g3b, questions, calendar)
    if llm is not None:
        try:
            return llm.draft_letter(f), "Claude"
        except Exception:
            pass
    cash = g3b["cash_payable"]; total = sum(int(v) for v in cash.values())
    asks = [q for q in questions if q["audience"] == CLIENT and q["status"] == "open"]
    notes = [q for q in questions if q["audience"] == CLIENT and q["status"] == "info"]
    out = [f"Dear {client['name']} team,", "",
           f"Your books for {period} are done. GST payable this month is Rs {total:,}. We will share the challan once you approve.",
           "Due dates: " + "; ".join(f"{d['what']} by {d['due']}" for d in calendar) + "."]
    if asks:
        out += ["", "We need your help with these:"] + [f"{i}. {q['title']}" for i, q in enumerate(asks, 1)]
    if notes:
        out += ["", "For your information:"] + [f"- {q['title']}" for q in notes]
    out += ["", "Regards,", "Munshi (your accounting team)"]
    return "\n".join(out), "template"
