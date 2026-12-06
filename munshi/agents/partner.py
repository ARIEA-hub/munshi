"""Partner agent: the supervisor. It does not redo the work; it checks it the way a reviewing partner would, and
decides whether the month can go to a person for sign-off or must wait. It cannot file: filing needs a person."""
from __future__ import annotations

from decimal import Decimal

from ..rules import HEADS


def review(lines, decisions, bills, sales, g3b, tb, gstr2b, questions):
    checks = []

    def check(name, ok, detail):
        checks.append({"check": name, "passed": bool(ok), "detail": detail})

    check("Trial balance balances", tb["balanced"], f"Dr {tb['total_debit']} / Cr {tb['total_credit']}")
    unbooked = [ln["idx"] for ln in lines if ln["idx"] not in decisions]
    check("Every bank line booked", not unbooked, f"{len(lines)} lines, {len(unbooked)} unbooked")
    bank = next((r for r in tb["rows"] if r["account"] == "1200"), None)
    closing = lines[-1]["balance"] if lines else Decimal(0)
    check("Bank in books equals the statement", bank and Decimal(bank["debit"]) - Decimal(bank["credit"]) == closing,
          f"statement closing {closing}")
    out_books = sum(sum(s[h] for h in HEADS) for s in sales)
    check("Output tax in books equals GSTR-3B", out_books == sum(g3b["_output"].values()), f"{out_books}")
    keys2b = {(r["supplier_gstin"], r["invoice_no"]) for r in gstr2b}
    claimed = [b for b in bills if b.get("itc") == "ELIGIBLE" and not b.get("duplicate")]
    check("Every credit claimed is in GSTR-2B", all((b["gstin"], b["invoice_no"]) in keys2b for b in claimed), f"{len(claimed)} bills claimed")
    check("No credit on blocked items (s.17(5))", not any(b.get("itc") == "ELIGIBLE" and b.get("account") in ("6600", "3200") for b in bills), "food, personal")
    check("No bill booked twice", len({(b["gstin"], b["invoice_no"]) for b in claimed}) == len(claimed), "")

    open_decisions = [q for q in questions if q["status"] == "open" and q["mode"] == "decide"]
    open_acks = [q for q in questions if q["status"] == "open" and q["mode"] == "acknowledge"]
    if not all(c["passed"] for c in checks):
        status = "Blocked: a check failed"
    elif open_decisions:
        status = "Waiting for decisions"
    else:
        status = "Ready for partner sign-off"
    return {"checks": checks, "status": status, "open_decisions": len(open_decisions), "open_acknowledgements": len(open_acks)}
