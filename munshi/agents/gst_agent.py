"""GST agent: purchase bills to input credit, sales to output tax, then the GSTR-3B draft.

Conservative by design: credit is claimed only when the law allows it today. The supplier has to show the bill in
GSTR-2B with matching amounts, the GSTIN has to be valid, and the item must not be blocked by s.17(5). Anything else is
held, not lost, and the client is told why.
"""
from __future__ import annotations

from decimal import Decimal

from ..rules import gstin_valid, gst_set_off, money, BLOCKED_ITC_ACCOUNTS, HEADS
from .common import question

NAME = "GST"

# When a bill's description is lost (a cropped photo), the supplier's own name often says what it sells.
VENDOR_NAME_HINTS = [(r"cater|food|restaurant|kitchen|tiffin|meals|canteen", "6600"),
                     (r"software|cloud|hosting|saas", "6400")]
ACCOUNT_HINTS = [("cater|lunch|food|meal", "6600"), ("software|licence|license|subscription", "6400"),
                 ("professional|services|design|development|consult", "6800"), ("goods|challan|items|material", "5100")]


def classify_bills(bills, gstr2b, memory, cid, period, answers):
    import re
    questions = []
    in_2b = {(r["supplier_gstin"], r["invoice_no"]): r for r in gstr2b}
    seen_now = set()
    vendor_acc = memory.client(cid).setdefault("vendor_accounts", {})
    for b in bills:
        b["questions"] = []
        keyed = answers.get(f"EXTRACTION_FAILED:{b['file']}")
        if isinstance(keyed, dict):  # a person keyed the bill in by hand
            for k, v in keyed.items():
                b[k] = money(v) if k in HEADS + ("taxable", "total") else v
            b["missing"] = []
            b["arithmetic_ok"] = b["taxable"] + sum(b[h] for h in HEADS) == b["total"]
        desc = (b.get("description") or "").lower()
        cat = answers.get(f"BILL_CATEGORY:{b['file']}")
        b["account"], b["account_from"] = next(((acc, how) for acc, how in [
            (b.get("account"), "keyed in"), (cat, "a person"),
            (next((acc for pat, acc in ACCOUNT_HINTS if re.search(pat, desc)), None), "description"),
            (vendor_acc.get(b.get("gstin") or ""), "this supplier's earlier bills"),
            (next((acc for pat, acc in VENDOR_NAME_HINTS if re.search(pat, (b.get("vendor") or "").lower())), None), "supplier name")]
            if acc), (None, None))
        if b["missing"] or not b["arithmetic_ok"]:
            q = question("EXTRACTION_FAILED", b["file"], f"Could not read {b['file']} reliably",
                         f"Missing: {', '.join(b['missing']) or 'none'}; totals add up: {b['arithmetic_ok']}. A person should key it in.", NAME, ref=b["file"])
            if keyed:
                q["status"], q["answer"] = "answered", "keyed in"
            questions.append(q); b["itc"] = "HOLD"; b["account"] = b["account"] or "6900"; b["duplicate"] = False
            continue
        if b["account"]:
            vendor_acc[b["gstin"]] = b["account"]
        key = (b["gstin"], b["invoice_no"])
        earlier = memory.bill_seen(cid, *key)
        if key in seen_now or (earlier and earlier != period):
            b["duplicate"] = True
            questions.append(question("DUPLICATE_BILL", b["file"], f"{b['file']} is a copy of bill {b['invoice_no']} from {b['vendor']}",
                                      f"Already booked{' in ' + earlier if earlier and earlier != period else ' this month'}. Not booked again.", NAME, ref=b["invoice_no"]))
            continue
        b["duplicate"] = False
        seen_now.add(key)
        tax = {h: b[h] for h in HEADS}
        if not b["account"]:
            # Everything else on the bill was read, so every other check still runs; only the category waits for a person.
            questions.append(question("BILL_CATEGORY", b["file"], f"What did {b['vendor']} supply on bill {b['invoice_no']}?",
                                      "The description is missing from the photo. Credit is held until we know it isn't a blocked item (s.17(5)).",
                                      NAME, ref=b["invoice_no"], amount=sum(tax.values())))
            b["account"], b["itc"] = "6900", "HOLD"
            r = in_2b.get(key)
            if not gstin_valid(b["gstin"]):
                questions.append(question("INVALID_GSTIN", b["file"], f"Supplier GSTIN on bill {b['invoice_no']} is not valid: {b['gstin']}",
                                          "The check digit fails. Credit is held until the supplier issues a corrected bill.", NAME, ref=b["invoice_no"], amount=sum(tax.values())))
            elif not (r and all(r[h] == b[h] for h in HEADS) and r["taxable"] == b["taxable"]):
                questions.append(question("NOT_IN_GSTR2B", b["file"], f"{b['vendor']} has not reported bill {b['invoice_no']} in GSTR-2B",
                                          "Credit can only be claimed once the supplier files, so it is held for now.", NAME, ref=b["invoice_no"], amount=sum(tax.values())))
        elif b["account"] in BLOCKED_ITC_ACCOUNTS:
            b["itc"] = "BLOCKED"
        elif not gstin_valid(b["gstin"]):
            b["itc"] = "HOLD"
            questions.append(question("INVALID_GSTIN", b["file"], f"Supplier GSTIN on bill {b['invoice_no']} is not valid: {b['gstin']}",
                                      "The check digit fails. Credit is held until the supplier issues a corrected bill.", NAME, ref=b["invoice_no"], amount=sum(tax.values())))
        else:
            r = in_2b.get(key)
            if r and all(r[h] == b[h] for h in HEADS) and r["taxable"] == b["taxable"]:
                b["itc"] = "ELIGIBLE"
            else:
                b["itc"] = "HOLD"
                questions.append(question("NOT_IN_GSTR2B", b["file"], f"{b['vendor']} has not reported bill {b['invoice_no']} in GSTR-2B" if not r else
                                          f"GSTR-2B amounts differ for bill {b['invoice_no']}", "Credit can only be claimed once the supplier files, so it is held for now.",
                                          NAME, ref=b["invoice_no"], amount=sum(tax.values())))
    return questions


def gstr3b(sales, bills):
    out = {h: Decimal("0.00") for h in HEADS}
    taxable_out = Decimal("0.00")
    for s in sales:
        taxable_out += s["taxable"]
        for h in HEADS:
            out[h] += s[h]
    elig = {h: Decimal("0.00") for h in HEADS}
    blocked = {h: Decimal("0.00") for h in HEADS}
    held = {h: Decimal("0.00") for h in HEADS}
    for b in bills:
        if b.get("duplicate") or b.get("missing"):
            continue
        tgt = {"ELIGIBLE": elig, "BLOCKED": blocked, "HOLD": held}[b["itc"]]
        for h in HEADS:
            tgt[h] += b[h]
    so = gst_set_off(out, elig)
    s = lambda d: {h: str(money(v)) for h, v in d.items()}
    return {
        "3.1(a) outward taxable supplies": {"taxable_value": str(taxable_out), **s(out)},
        "4(A)(5) all other ITC (in GSTR-2B)": s(elig),
        "4(D)(1) ineligible ITC, s.17(5)": s(blocked),
        "held: not yet claimable": s(held),
        "set_off": so["set_off"],
        "cash_payable": {h: str(v) for h, v in so["cash_payable"].items()},
        "credit_carried_forward": {h: str(v) for h, v in so["credit_carried_forward"].items()},
        "_output": out, "_itc": elig, "_cash": so["cash_payable"],
    }
