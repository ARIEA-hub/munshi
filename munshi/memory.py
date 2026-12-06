"""What the firm remembers between months: the way a good junior learns from the senior's corrections.

- merchant_rules (firm-wide): bank narration merchant -> account, learned from people's answers. Merchant categories
  aren't private, and every new client benefits from earlier ones.
- per client: bills already booked (duplicate check across months) and contractor payments this financial year (TDS).
"""
from __future__ import annotations

from . import jsonio

import json, os, re
from decimal import Decimal


def merchant_key(narration: str) -> str:
    n = narration.upper()
    m = re.match(r"UPI/(?:DR|CR)/\d+/([^/]+)/", n)
    if m:
        return m.group(1).strip()
    m = re.match(r"NEFT (?:DR|CR)-(?:[A-Z]{4}0\d+-)?([^-]+)-", n)
    if m:
        return m.group(1).strip()
    m = re.match(r"UPI-([^-]+)-", n) or re.match(r"POS \w+ (.+)", n) or re.match(r"(?:BY|TO) TRANSFER-NEFT\*[^*]*\*[^*]*\*(.+)", n)
    if m:
        return m.group(1).strip()
    return re.sub(r"\s+", " ", re.sub(r"[\d/:.\-]+", " ", n)).strip()[:40]


class Memory:
    def __init__(self, path: str | None = None):
        self.path = path
        self.data = {"merchant_rules": {}, "clients": {}}
        if path and os.path.exists(path):
            self.data = jsonio.load(path)

    def save(self):
        if self.path:
            jsonio.save(self.data, self.path, indent=1, default=str)

    # firm-wide
    def rule_for(self, narration: str) -> str | None:
        return self.data["merchant_rules"].get(merchant_key(narration))

    def learn(self, narration: str, account: str):
        self.data["merchant_rules"][merchant_key(narration)] = account

    # per client
    def client(self, cid: str) -> dict:
        return self.data["clients"].setdefault(cid, {"bills": {}, "contractor_by_period": {}})

    def bill_seen(self, cid: str, gstin: str, invoice_no: str) -> str | None:
        return self.client(cid)["bills"].get(f"{gstin}|{invoice_no}")

    def remember_bill(self, cid: str, gstin: str, invoice_no: str, where: str):
        self.client(cid)["bills"].setdefault(f"{gstin}|{invoice_no}", where)

    def contractor_fy(self, cid: str, before_period: str) -> Decimal:
        """Contractor payments booked in earlier months of the same financial year (April to March)."""
        y, m = map(int, before_period.split("-"))
        fy_start = f"{y if m >= 4 else y - 1}-04"
        per = self.client(cid).setdefault("contractor_by_period", {})
        return sum((Decimal(v) for p, v in per.items() if fy_start <= p < before_period), Decimal("0"))

    def set_contractor(self, cid: str, period: str, amount: Decimal):
        self.client(cid).setdefault("contractor_by_period", {})[period] = str(amount)
