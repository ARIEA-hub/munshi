"""Intake agent: reads what the client sent and turns it into clean records. Anything it cannot read becomes a question;
it never guesses a number."""
from __future__ import annotations

from .. import jsonio

import csv, json, os, re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from ..rules import money

NAME = "Intake"


def read_bank(path: str) -> tuple[list[dict], list[str]]:
    lines, problems = [], []
    with open(path, encoding="utf-8-sig") as f:
        for i, row in enumerate(csv.DictReader(f), start=1):
            try:
                d = datetime.strptime(row["Txn Date"].strip(), "%d/%m/%Y").date()
                dr = money(row["Withdrawal"].replace(",", "") or 0)
                cr = money(row["Deposit"].replace(",", "") or 0)
                bal = money(row["Balance"].replace(",", ""))
            except (KeyError, ValueError, InvalidOperation) as e:
                problems.append(f"bank.csv row {i} could not be read ({e.__class__.__name__}); left for a person")
                continue
            lines.append({"idx": len(lines), "date": d.isoformat(), "narration": row["Narration"].strip(), "debit": dr, "credit": cr, "balance": bal})
    # The running balance must agree line by line: catches a missing or altered row.
    for a, b in zip(lines, lines[1:]):
        if a["balance"] + b["credit"] - b["debit"] != b["balance"]:
            problems.append(f"bank.csv balance does not carry from {a['date']} to {b['date']}: a row may be missing")
            break
    return lines, problems


def read_sales(path: str) -> list[dict]:
    rows = jsonio.load(path)
    for r in rows:
        for k in ("taxable", "igst", "cgst", "sgst", "total"):
            r[k] = money(r[k])
        r["rate"] = Decimal(r["rate"])
    return rows


def read_gstr2b(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    rows = jsonio.load(path).get("b2b", [])
    for r in rows:
        for k in ("taxable", "igst", "cgst", "sgst"):
            r[k] = money(r[k])
    return rows


# ---------------------------------------------------------------- bills (text from OCR)
_GSTIN = re.compile(r"\b(\d{2}[A-Z0-9]{10}[0-9A-Z]Z[0-9A-Z])\b")
# Labels must sit on one line: "INVOICE" followed by a vendor called "NOVA..." on the next line is not "Invoice No".
_INVNO = re.compile(r"(?:Invoice[ \t]*No\b\.?|Inv[ \t]*No\b\.?|Bill[ \t]*#|Tax[ \t]*Invoice[ \t]*No\b:?)[ \t]*:?[ \t]*([A-Z0-9][A-Z0-9/\-]*\d[A-Z0-9/\-]*)", re.I)
_DATE = re.compile(r"Date\s*:?\s*(\d{2}[/.\-](?:\d{2}|[A-Za-z]{3})[/.\-]\d{2,4})")


def fix_ocr(text: str) -> str:
    """Undo the commonest OCR misreads inside words (0 for o, 1 for l, 5 for s) without touching numbers or codes:
    only tokens that are mostly letters with a stray digit are changed, so 'Tota1' becomes 'Total' but 'XL-6256' stays."""
    def fix(m):
        tok = m.group(0)
        letters = sum(c.isalpha() for c in tok)
        if letters >= 3 and sum(c.isdigit() for c in tok) == 1:
            return tok.replace("0", "o").replace("1", "l").replace("5", "s")
        return tok
    return re.sub(r"\b[A-Za-z]*[015][A-Za-z]*\b", fix, text)
_AMT = r"(?:Rs\.?\s*)?([\d,]+\.\d{2})"


def _amount(text: str, label: str) -> Decimal | None:
    m = re.search(label + r"[^\n\d]*" + _AMT, text, re.I)
    return money(m.group(1).replace(",", "")) if m else None


def _date(s: str) -> str | None:
    for fmt in ("%d/%m/%Y", "%d-%b-%y", "%d.%m.%Y", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def parse_bill(text: str, buyer_gstin: str) -> dict:
    text = fix_ocr(text)
    lines =[l.strip() for l in text.splitlines() if l.strip()]
    gstins = [g for g in _GSTIN.findall(text) if g != buyer_gstin]
    inv = _INVNO.search(text)
    dm = _DATE.search(text)
    vendor = next((l for l in lines[1:4] if not re.search(r"GST|Invoice|Inv |Bill|Date", l, re.I)), None)
    desc = re.search(r"Description:\s*(.+)", text)
    bill = {
        "vendor": vendor.title() if vendor else None,
        "gstin": gstins[0] if gstins else None,
        "invoice_no": inv.group(1) if inv else None,
        "date": _date(dm.group(1)) if dm else None,
        "description": desc.group(1).strip() if desc else "",
        "taxable": _amount(text, r"Taxable\s*value"),
        "igst": _amount(text, r"\bIGST") or money(0),
        "cgst": _amount(text, r"\bCGST") or money(0),
        "sgst": _amount(text, r"\bSGST") or money(0),
        "total": _amount(text, r"(?:Grand\s*Total|Amount\s*Payable|\bTotal)"),
    }
    missing = [k for k in ("vendor", "gstin", "invoice_no", "date", "taxable", "total") if not bill[k]]
    bill["missing"] = missing
    bill["arithmetic_ok"] = not missing and bill["taxable"] + bill["igst"] + bill["cgst"] + bill["sgst"] == bill["total"]
    return bill


def read_bills(folder: str, buyer_gstin: str) -> list[dict]:
    out = []
    if not os.path.isdir(folder):
        return out
    for fname in sorted(os.listdir(folder)):
        with open(os.path.join(folder, fname), encoding="utf-8", errors="replace") as f:
            b = parse_bill(f.read(), buyer_gstin)
        b["file"] = fname
        out.append(b)
    return out


def read_note(path: str) -> str | None:
    """The client's covering note, as plain text (shown to a person, never executed)."""
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as f:
        text = " ".join(f.read().split())
    return text or None
