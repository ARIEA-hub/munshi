"""Indian bookkeeping and GST rules the agents apply. Deterministic code, never the LLM, does all money math.

Simplified for a small regular GST taxpayer filing monthly. Values marked VERIFY should be confirmed with a CA before real
use: tax law changes every budget.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

# ---------------------------------------------------------------- chart of accounts
ACCOUNTS = {
    "1100": ("Cash", "asset"),
    "1200": ("Bank", "asset"),
    "1300": ("Trade receivables", "asset"),
    "1400": ("Input GST (eligible ITC)", "asset"),
    "1410": ("Input GST on hold (not yet in GSTR-2B)", "asset"),
    "2100": ("Trade payables", "liability"),
    "2200": ("Output GST", "liability"),
    "2300": ("GST payable (cash ledger)", "liability"),
    "2310": ("TDS payable", "liability"),
    "2500": ("Loans", "liability"),
    "3100": ("Owner's capital", "equity"),
    "3200": ("Owner's drawings", "equity"),
    "4100": ("Sales / fees", "income"),
    "4200": ("Interest income", "income"),
    "5100": ("Purchases (goods for resale)", "expense"),
    "6100": ("Rent", "expense"),
    "6200": ("Salaries", "expense"),
    "6300": ("Electricity", "expense"),
    "6310": ("Internet and phone", "expense"),
    "6400": ("Software subscriptions", "expense"),
    "6500": ("Fuel and travel", "expense"),
    "6600": ("Staff food and welfare", "expense"),
    "6700": ("Bank charges", "expense"),
    "6800": ("Contractor and professional fees", "expense"),
    "6900": ("Suspense: needs a decision", "expense"),
    "6950": ("Rounding off", "expense"),
}

# Categories a bank line can be booked to directly (no invoice or bill behind it).
DIRECT_CATEGORIES = ["6100", "6200", "6300", "6310", "6400", "6500", "6600", "6700", "6800",
                     "2300", "2310", "2500", "3200", "1100", "4200", "3100"]

# ITC blocked by s.17(5) CGST Act (subset relevant here): food and beverages, outdoor catering, personal consumption.
BLOCKED_ITC_ACCOUNTS = {"6600", "3200"}

# ---------------------------------------------------------------- money
PAISA = Decimal("0.01")


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(PAISA, rounding=ROUND_HALF_UP)


def rupees(x) -> Decimal:
    """GST and TDS are paid in whole rupees."""
    return Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------- GSTIN
_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
STATES = {"27": "Maharashtra", "29": "Karnataka", "33": "Tamil Nadu", "07": "Delhi", "24": "Gujarat", "36": "Telangana"}


def gstin_check_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        product = _GSTIN_CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return _GSTIN_CHARS[(36 - total % 36) % 36]


def gstin_valid(g: str | None) -> bool:
    if not g or len(g) != 15:
        return False
    g = g.upper()
    if any(c not in _GSTIN_CHARS for c in g) or not g[:2].isdigit() or g[13] != "Z":
        return False
    return gstin_check_char(g[:14]) == g[14]


def state_of(gstin: str) -> str:
    return gstin[:2]


# ---------------------------------------------------------------- GST set-off (s.49 / s.49A / s.49B, simplified)
HEADS = ("igst", "cgst", "sgst")


def gst_set_off(output: dict, itc: dict) -> dict:
    """Use input credit against output tax in the order the law requires, and return cash payable per head.

    IGST credit goes first against IGST, then CGST, then SGST. CGST credit goes against CGST, then IGST, and never
    against SGST. SGST credit goes against SGST, then IGST, and never against CGST. Credit left over carries forward.
    """
    out = {h: money(output.get(h, 0)) for h in HEADS}
    cr = {h: money(itc.get(h, 0)) for h in HEADS}
    used = []

    def use(src, dst):
        amt = min(cr[src], out[dst])
        if amt > 0:
            cr[src] -= amt
            out[dst] -= amt
            used.append((src, dst, amt))

    for dst in ("igst", "cgst", "sgst"):
        use("igst", dst)
    use("cgst", "cgst"); use("cgst", "igst")
    use("sgst", "sgst"); use("sgst", "igst")
    return {"cash_payable": {h: rupees(out[h]) for h in HEADS},
            "credit_carried_forward": {h: cr[h] for h in HEADS},
            "set_off": [{"credit": s, "against": d, "amount": str(a)} for s, d, a in used]}


def split_tax(taxable: Decimal, rate: Decimal, supplier_state: str, place_of_supply: str) -> dict:
    tax = money(taxable * rate / 100)
    if supplier_state == place_of_supply:
        half = money(tax / 2)
        return {"igst": Decimal("0.00"), "cgst": half, "sgst": tax - half}
    return {"igst": tax, "cgst": Decimal("0.00"), "sgst": Decimal("0.00")}


# ---------------------------------------------------------------- TDS s.194C (contractors). VERIFY each budget.
TDS_194C_SINGLE = Decimal("30000")
TDS_194C_AGGREGATE = Decimal("100000")
TDS_194C_RATE_OTHERS = Decimal("2")


def tds_194c_due(payment: Decimal, aggregate_before: Decimal) -> bool:
    return payment > TDS_194C_SINGLE or aggregate_before + payment > TDS_194C_AGGREGATE


# ---------------------------------------------------------------- due dates (monthly filer). VERIFY.
def due_dates(year: int, month: int) -> list[dict]:
    ny, nm = (year + 1, 1) if month == 12 else (year, month + 1)
    return [
        {"what": "TDS deposit for the month", "due": date(ny, nm, 7).isoformat()},
        {"what": "GSTR-1 (outward supplies)", "due": date(ny, nm, 11).isoformat()},
        {"what": "GSTR-3B (summary return and tax payment)", "due": date(ny, nm, 20).isoformat()},
    ]
