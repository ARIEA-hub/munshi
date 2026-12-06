"""Books: every decision becomes a balanced double-entry journal, and the trial balance must balance."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from ..rules import ACCOUNTS, HEADS, money


def post(lines, decisions, sales, bills, g3b):
    journal = []

    def j(date, narration, entries, source):
        dr = sum(e[1] for e in entries); cr = sum(e[2] for e in entries)
        assert dr == cr, f"unbalanced entry {narration}: {dr} vs {cr}"
        journal.append({"date": date, "narration": narration, "source": source,
                        "entries": [{"account": a, "debit": str(d), "credit": str(c)} for a, d, c in entries if d or c]})

    Z = Decimal("0.00")
    if lines:
        first = lines[0]
        opening = first["balance"] - first["credit"] + first["debit"]
        j(first["date"], "Opening bank balance", [("1200", opening, Z), ("3100", Z, opening)], "opening")
    for ln in lines:
        d = decisions[ln["idx"]]
        acc = d["account"] or "6900"
        if ln["credit"]:
            j(ln["date"], ln["narration"], [("1200", ln["credit"], Z), (acc, Z, ln["credit"])], f"bank:{ln['idx']}")
        else:
            j(ln["date"], ln["narration"], [(acc, ln["debit"], Z), ("1200", Z, ln["debit"])], f"bank:{ln['idx']}")
    for s in sales:
        tax = sum(s[h] for h in HEADS)
        j(s["date"], f"Sales invoice {s['invoice_no']} {s['customer']}", [("1300", s["total"], Z), ("4100", Z, s["taxable"]), ("2200", Z, tax)], f"invoice:{s['invoice_no']}")
    for b in bills:
        if b.get("duplicate") or b.get("missing") or not b.get("arithmetic_ok"):
            continue
        tax = sum(b[h] for h in HEADS)
        if b["itc"] == "BLOCKED":
            e = [(b["account"], b["total"], Z)]
        else:
            e = [(b["account"], b["taxable"], Z), ("1400" if b["itc"] == "ELIGIBLE" else "1410", tax, Z)]
        j(b["date"], f"Bill {b['invoice_no']} {b['vendor']}", e + [("2100", Z, b["total"])], f"bill:{b['file']}")
    out = sum(g3b["_output"].values()); itc = sum(g3b["_itc"].values()); cash = sum(g3b["_cash"].values())
    cf = sum(Decimal(v) for v in g3b["credit_carried_forward"].values())
    used = itc - cf
    rounding = money(out - used - cash)
    if out or itc:
        e = [("2200", out, Z), ("1400", Z, used), ("2300", Z, cash)]
        e.append(("6950", Z, rounding) if rounding > 0 else ("6950", -rounding, Z))
        j(lines[-1]["date"] if lines else "", "GST set-off for the month (GSTR-3B)", e, "gst")
    return journal


def trial_balance(journal):
    bal = defaultdict(lambda: [Decimal("0.00"), Decimal("0.00")])
    for je in journal:
        for e in je["entries"]:
            bal[e["account"]][0] += Decimal(e["debit"]); bal[e["account"]][1] += Decimal(e["credit"])
    rows = []
    for acc in sorted(bal):
        dr, cr = bal[acc]
        net = dr - cr
        rows.append({"account": acc, "name": ACCOUNTS.get(acc, ("Rounding off",))[0], "debit": str(net if net > 0 else Decimal("0.00")),
                     "credit": str(-net if net < 0 else Decimal("0.00"))})
    tdr = sum(Decimal(r["debit"]) for r in rows); tcr = sum(Decimal(r["credit"]) for r in rows)
    return {"rows": rows, "total_debit": str(tdr), "total_credit": str(tcr), "balanced": tdr == tcr}
