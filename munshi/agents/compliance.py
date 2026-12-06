"""Compliance agent: TDS on contractor payments (s.194C) and the month's filing calendar."""
from __future__ import annotations

from ..rules import tds_194c_due, due_dates, TDS_194C_RATE_OTHERS, money
from .common import question

NAME = "Compliance"


def check_tds(bills, memory, cid, period, answers):
    """Bills are taken in the order received so the financial-year total crosses the threshold at the right bill."""
    questions = []
    agg = start = memory.contractor_fy(cid, period)
    for b in bills:
        if b.get("duplicate") or b.get("account") != "6800" or b.get("paid_line") is None:
            continue
        if tds_194c_due(b["taxable"], agg):
            tds = money(b["taxable"] * TDS_194C_RATE_OTHERS / 100)
            q = question("TDS_NOT_DEDUCTED", b["invoice_no"], f"TDS of about {tds} was due on {b['vendor']} bill {b['invoice_no']}",
                         f"Contractor paid {b['total']} in full. Above the s.194C limit (single bill over 30,000 or over 1,00,000 this year; "
                         f"{agg} paid to contractors before this bill). Decide: recover from the vendor, or deposit TDS with interest.",
                         NAME, ref=b["invoice_no"], line=b["paid_line"], amount=tds)
            if answers.get(q["id"]):
                q["status"], q["answer"] = "answered", answers[q["id"]]
            questions.append(q)
        agg += b["taxable"]
    return questions, agg - start


def calendar(period: str):
    y, m = map(int, period.split("-"))
    return due_dates(y, m)
