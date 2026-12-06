"""Bookkeeper agent: decides where every bank line goes.

Matching against documents comes first (a receipt against an invoice, a payment against a bill), then the firm's
starter rules, then what the firm has learned from people's answers, then Claude if it is configured. If none of those
is sure, the line becomes a question with a suggestion attached; it is never forced into a guess.
"""
from __future__ import annotations

import re
from decimal import Decimal

from ..memory import merchant_key
from .common import question, name_key, looks_like_business

NAME = "Bookkeeper"

STARTER_RULES = [
    (r"\bRENT\b", "6100"), (r"\bSALARY\b", "6200"), (r"CPIN|GST CHALLAN", "2300"), (r"LOAN EMI|\bEMI\b", "2500"),
    (r"ATM WDL", "1100"), (r"INT\.PD", "4200"), (r"CHGS|CHARGES", "6700"),
    (r"ELECTRICITY|MSEDCL|BESCOM|CITYPOWER", "6300"), (r"BROADBAND|POSTPAID|MOBILE", "6310"),
    (r"HOSTING|SUBSCRIPTION|SOFTWARE", "6400"), (r"FUEL|PETROL|\bCAB\b|RIDES", "6500"), (r"FOODS|CANTEEN", "6600"),
]
PERSONAL_HINTS = r"SCHOOL FEES|JEWELL|HOLIDAY|RESORT|PERSONAL"
LLM_CONFIDENCE_BAR = 0.85
# Accounts that only a document can justify: supplier payments need a bill, customer receipts need an invoice.
DOCUMENT_BACKED = {"2100", "1300"}


def names_in(keys, narration):
    """Party names that appear in the narration as whole words, longest first. Whole words, because 'INDUS' is inside
    'PINNACLE INDUSTRIES'; sorted, because set order changes between runs and the answer must not."""
    hits = [k for k in keys if k and re.search(r"(?<![A-Z0-9])" + re.escape(k) + r"(?![A-Z0-9])", narration)]
    return sorted(hits, key=lambda k: (-len(k), k))


def decide_bank_lines(lines, sales, bills, memory, answers, llm=None, business="small business", known_vendors=()):
    """Return (decisions, questions). decisions[idx] = {account, ref, how, confident}."""
    decisions, questions = {}, []
    open_inv = {s["invoice_no"]: s for s in sales}
    bill_by_vendor = {}
    for b in bills:
        if b.get("vendor") and not b.get("duplicate"):
            bill_by_vendor.setdefault(name_key(b["vendor"]), []).append(b)
    vendor_keys = set(bill_by_vendor) | {name_key(v) for v in known_vendors}
    customers = {name_key(s["customer"]) for s in sales}

    # Exact receipts are matched first across the whole month, so an earlier part payment cannot take the invoice that a
    # later full payment settles exactly (found by the held-out evaluation, v1).
    prematched = {}
    for ln in lines:
        if ln["credit"] > 0:
            n = ln["narration"].upper()
            cust = next(iter(names_in(customers, n)), None)
            exact = [s for s in open_inv.values() if cust and name_key(s["customer"]) == cust and s["total"] == ln["credit"]]
            exact.sort(key=lambda s: s["invoice_no"].split("/")[-1] not in n)
            if exact:
                prematched[ln["idx"]] = open_inv.pop(exact[0]["invoice_no"])["invoice_no"]

    for ln in lines:
        if ln["idx"] in prematched:
            decisions[ln["idx"]] = {"account": "1300", "how": "matched invoice", "ref": prematched[ln["idx"]], "confident": True}
            continue
        n = ln["narration"].upper()
        qid_base = str(ln["idx"])
        amount = ln["credit"] or ln["debit"]

        def done(account, how, ref=None, confident=True):
            decisions[ln["idx"]] = {"account": account, "how": how, "ref": ref, "confident": confident}

        def ask(kind, title, detail, suggested):
            q = question(kind, qid_base, title, detail, NAME, line=ln["idx"], suggested=suggested, amount=amount)
            ans = answers.get(q["id"])
            if ans:
                q["status"], q["answer"] = "answered", ans
            questions.append(q)
            acct = ans if ans and ans not in ("ok", "noted") else suggested
            done(acct or "6900", "person" if ans else "suggested", confident=bool(ans))

        # 1. receipts against sales invoices
        if ln["credit"] > 0 and not re.search(r"INT\.PD", n):
            cust = next(iter(names_in(customers, n)), None)
            if cust:
                cands = [s for s in open_inv.values() if name_key(s["customer"]) == cust]
                exact = [s for s in cands if s["total"] == ln["credit"]]
                exact.sort(key=lambda s: s["invoice_no"].split("/")[-1] not in n)
                if exact:
                    s = exact[0]; open_inv.pop(s["invoice_no"])
                    done("1300", "matched invoice", ref=s["invoice_no"]); continue
                part = [s for s in cands if s["total"] > ln["credit"] >= s["total"] * Decimal("0.85")]
                if part:
                    s = part[0]; open_inv.pop(s["invoice_no"])
                    ask("SHORT_PAYMENT", f"{s['customer']} paid {ln['credit']} against invoice {s['invoice_no']} of {s['total']}",
                        "Part payment. The balance stays receivable until the client tells us why (TDS, discount, dispute).", "1300")
                    decisions[ln["idx"]]["ref"] = questions[-1]["ref"] = s["invoice_no"]; continue
            if not any(re.search(p, n) for p, _ in STARTER_RULES):
                ask("UNEXPLAINED_RECEIPT", f"Money received with no invoice: {ln['credit']} on {ln['date']}",
                    "Could be an unbilled sale (GST due), a loan, or the owner's own money. Only the client knows.", None)
                continue

        # 2. payments against purchase bills
        if ln["debit"] > 0 and "NEFT" in n and not re.search(r"\bRENT\b|\bSALARY\b", n):
            found = names_in(vendor_keys, n)
            vk = found[0] if found else None
            hit = []
            for k in found:  # the supplier whose bill matches wins over a shorter name that happens to appear
                cands = bill_by_vendor.get(k, [])
                hit = [b for b in cands if b.get("invoice_no") and b["invoice_no"].upper() in n] or [b for b in cands if b.get("total") == ln["debit"]]
                if hit:
                    break
            if hit:
                done("2100", "matched bill", ref=hit[0]["invoice_no"]); hit[0]["paid_line"] = ln["idx"]; continue
            if vk or looks_like_business(n):
                ask("MISSING_BILL", f"Paid {ln['debit']} to {merchant_key(n).title()} with no bill",
                    "Booked as an advance to the supplier. No input credit can be claimed until the bill arrives.", "2100")
                continue

        # 3. personal spending through the business account: suggest drawings, but the client must confirm
        if re.search(PERSONAL_HINTS, n):
            ask("PERSONAL_EXPENSE", f"Looks personal: {merchant_key(n).title()} {ln['debit']}",
                "Personal spending is the owner's drawings, not a business expense. Please confirm.", "3200")
            continue

        # 4. starter rules, 5. learned memory, 6. Claude
        rule = next((acc for p, acc in STARTER_RULES if re.search(p, n)), None)
        if rule:
            done(rule, "starter rule"); continue
        learned = memory.rule_for(n)
        if learned in DOCUMENT_BACKED and ln["debit"] > 0:
            # A learned rule never skips a document check: money to a supplier with no matching bill still needs the bill.
            ask("MISSING_BILL", f"Paid {ln['debit']} to {merchant_key(n).title()} with no bill",
                "Booked as an advance to the supplier. No input credit can be claimed until the bill arrives.", learned)
            continue
        if learned in DOCUMENT_BACKED:
            learned = None  # a receipt must match an invoice, never a remembered habit
        if learned:
            done(learned, "learned from a person's earlier answer"); continue
        title = f"Where does '{merchant_key(n).title()}' go?"
        detail = f"{ln['date']}: {ln['narration']} ({amount}). No rule or past answer covers it."
        if f"UNKNOWN_CATEGORY:{qid_base}" in answers:
            ask("UNKNOWN_CATEGORY", title, detail, None); continue
        if llm is not None:
            try:
                r = llm.categorise(ln["narration"], str(amount), "money out" if ln["debit"] else "money in", business)
                if r.get("account") and r.get("confidence", 0) >= LLM_CONFIDENCE_BAR:
                    done(r["account"], f"Claude ({r['confidence']:.2f}): {r.get('reason', '')[:80]}"); continue
                suggestion = r.get("account")
            except Exception as e:  # any model failure falls back to a person, never to a guess
                suggestion = None
                decisions.setdefault("_llm_errors", []).append(str(e)[:120])
        else:
            suggestion = None
        ask("UNKNOWN_CATEGORY", title, detail, suggestion)
    return decisions, questions
