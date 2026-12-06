"""Synthetic client data with ground truth: fictional Indian small businesses, three months each.

Everything here is made up: names, GSTINs (valid checksums, random bodies), amounts. No real person's data is used
(hackathon rule). Each client-month gets what a real client sends a bookkeeping firm: a bank statement CSV, sales
invoices, purchase bills as messy text, the GSTR-2B file, and a note. Known traps are planted, and the right answers go
to a separate truth/ folder that the agents never read. Only the evaluator reads it.

    python -m munshi.synth --out data/demo --clients 12 --seed 7
"""
from __future__ import annotations

from . import jsonio

import argparse, csv, json, os, random, re, string
from datetime import date, timedelta
from decimal import Decimal

from .rules import gstin_check_char, split_tax, money, gst_set_off, tds_194c_due, STATES

MONTHS = [(2026, 4), (2026, 5), (2026, 6)]

FIRST = ["Kaveri", "Sahyadri", "Nilgiri", "Godavari", "Aravali", "Konkan", "Malabar", "Deccan", "Vindhya", "Narmada",
         "Tapti", "Shivalik", "Coromandel", "Saraswati", "Ganga", "Yamuna", "Bhima", "Chambal", "Kosi", "Sutlej", "Pennar",
         "Mahanadi", "Krishna", "Tungabhadra"]
KINDS = {
    "agency": ["Design Studio", "Digital Works", "Creative Labs"],
    "trader": ["Hardware Traders", "Electricals", "Steel Mart"],
    "boutique": ["Boutique", "Fabrics", "Ethnic Wear"],
}
CUSTOMER_WORDS = ["Apex", "Bluefin", "Crescent", "Dhruva", "Everest", "Falcon", "Garuda", "Horizon", "Indus", "Jasmine",
                  "Kestrel", "Lotus", "Meridian", "Nova", "Orchid", "Pinnacle", "Quartz", "Riverside", "Summit", "Tulip"]
SUFFIX = ["Pvt Ltd", "LLP", "Enterprises", "Industries", "Solutions", "& Co"]

# Merchants for direct expenses. "known" ones are in the bookkeeper's starter keyword rules; "novel" ones are not, so the
# rules alone cannot place them and memory (learned from human answers) or the LLM has to.
DIRECT = {
    "6300": {"known": ["CITYPOWER ELECTRICITY", "MSEDCL BILL PAY", "BESCOM BILLPAY"], "novel": ["URJA DISCOM PORTAL"]},
    "6310": {"known": ["SKYLINK BROADBAND", "AIRWAVE MOBILE POSTPAID"], "novel": ["NETVISTA FIBRE", "TELEDOT RECHARGE"]},
    "6400": {"known": ["CLOUDNEST HOSTING", "WORKSUITE SUBSCRIPTION", "ACCOUNTS SOFTWARE ANNUAL"], "novel": ["PIXELFORGE PRO", "TASKGRID INC"]},
    "6500": {"known": ["FUEL STATION", "PETROL PUMP", "CITYCAB RIDES"], "novel": ["SRI BALAJI FILLING STN", "METRO SMART CARD TOPUP", "REDLINE TRAVELS"]},
    "6600": {"known": ["ZESTO FOODS", "OFFICE CANTEEN"], "novel": ["CHAI POINT KIOSK", "ANNAPURNA CATERERS DAILY"]},
    "6700": {"known": ["CHGS INCL GST", "SMS ALERT CHARGES"], "novel": []},
}
HARD_MERCHANTS = {"6300": ["SHAKTI POWER CO"], "6310": ["ZOOMLINE ISP"], "6400": ["DESIGNHUB ANNUAL", "CODEVAULT SEATS"],
                  "6500": ["HIGHWAY TOLL TAG RECHARGE", "SWIFTMOVE TAXI"], "6600": ["BIRYANI HOUSE", "TIFFIN WALA"]}
PERSONAL = ["ST XAVIERS SCHOOL FEES", "TANISHKA JEWELLERS", "GOA HOLIDAY RESORT", "LIFESTYLE HOME DECOR PERSONAL"]
LANDLORDS = ["MR R K DESHPANDE", "MRS S IYER", "MR A K NAIR"]
EMPLOYEES = ["PRIYA", "ARJUN", "MEERA", "VIKRAM", "SANA", "RAHUL"]


def fake_gstin(rng: random.Random, state: str, valid: bool = True) -> str:
    pan = "".join(rng.choice(string.ascii_uppercase) for _ in range(5)) + "".join(rng.choice(string.digits) for _ in range(4)) + rng.choice(string.ascii_uppercase)
    first14 = state + pan + rng.choice("123456789") + "Z"
    check = gstin_check_char(first14)
    if not valid:  # a typo in the last character: a classic data-entry error that the checksum catches
        check = "0" if check != "0" else "1"
    return first14 + check


def d2s(x) -> str:
    return f"{x:.2f}"


class Builder:
    def __init__(self, rng: random.Random, cid: str, kind: str, name: str, state: str, hard: bool = False):
        self.rng, self.cid, self.kind, self.name, self.state, self.hard = rng, cid, kind, name, state, hard
        self.gstin = fake_gstin(rng, state)
        r = rng
        self.customers = [{"name": f"{w} {r.choice(SUFFIX)}", "gstin": fake_gstin(r, r.choice(list(STATES)))}
                          for w in r.sample(CUSTOMER_WORDS, 5)]
        vendor_kind = {"agency": ("contractor", "6800"), "trader": ("goods", "5100"), "boutique": ("goods", "5100")}[kind]
        self.vendors = [{"name": f"{w} {r.choice(SUFFIX)}", "gstin": fake_gstin(r, r.choice([state, state, "24", "07"])),
                         "type": vendor_kind[0], "account": vendor_kind[1]} for w in r.sample(CUSTOMER_WORDS, 4)]
        self.vendors.append({"name": "Annapurna Caterers", "gstin": fake_gstin(r, state), "type": "caterer", "account": "6600"})
        self.vendors.append({"name": "PixelForge Software", "gstin": fake_gstin(r, "29"), "type": "software", "account": "6400"})
        self.landlord = r.choice(LANDLORDS)
        self.rent = Decimal(r.choice([25000, 35000, 45000]))
        self.staff = r.sample(EMPLOYEES, r.randint(2, 4))
        self.salary = {e: Decimal(r.choice([18000, 22000, 28000, 35000])) for e in self.staff}
        self.recurring_novel = {acc: r.choice(m["novel"]) for acc, m in DIRECT.items() if m["novel"]}
        self.contractor_paid_fy = Decimal("0")
        self.balance = Decimal(r.choice([300000, 450000, 600000]))
        self.inv_seq = 100 + r.randint(0, 50)
        self.prev_gst_cash = None

    # ------------------------------------------------------------------ one month
    def month(self, y: int, m: int, outdir: str, truthdir: str):
        r = self.rng
        days = 30 if m in (4, 6, 9, 11) else 31
        dt = lambda d: date(y, m, min(d, days))
        bank, sales, bills, gstr2b, traps = [], [], [], [], []

        def bank_line(day, narr, debit=0, credit=0, account=None, ref=None, trap=None):
            if self.hard and r.random() < 0.4:
                narr = hard_narration(r, narr)
            bank.append({"date": dt(day), "narration": narr, "debit": money(debit), "credit": money(credit),
                         "truth_account": account, "truth_ref": ref, "trap": trap})

        rate = {"agency": Decimal(18), "trader": Decimal(18), "boutique": Decimal(5)}[self.kind]
        # ---- sales
        for _ in range(r.randint(4, 7)):
            c = r.choice(self.customers)
            self.inv_seq += 1
            no = f"{self.cid[-3:]}/{y % 100}-{(y + 1) % 100}/{self.inv_seq}"
            taxable = money(r.randrange(20000, 180000, 500))
            tax = split_tax(taxable, rate, self.state, c["gstin"][:2])
            total = taxable + sum(tax.values())
            inv = {"invoice_no": no, "date": dt(r.randint(1, 20)).isoformat(), "customer": c["name"], "customer_gstin": c["gstin"],
                   "place_of_supply": c["gstin"][:2], "taxable": d2s(taxable), "rate": str(rate),
                   **{k: d2s(v) for k, v in tax.items()}, "total": d2s(total)}
            sales.append(inv)
            fate = r.random()
            if fate < 0.65:
                bank_line(r.randint(5, days), f"NEFT CR-{r.choice(['HDFC', 'ICIC', 'SBIN', 'UTIB'])}000{r.randint(1000, 9999)}-{c['name'].upper()}-{r.choice(['INV ' + no.split('/')[-1], 'PAYMENT', 'BILL SETTLEMENT'])}",
                          credit=total, account="1300", ref=no)
            elif fate < 0.78:  # paid short: customer deducted something / disputes: needs a person
                short = money(total * Decimal(r.choice(["0.90", "0.95", "0.98"])))
                bank_line(r.randint(5, days), f"IMPS CR {c['name'].upper()[:18]} {r.randint(100000, 999999)}", credit=short,
                          account="1300", ref=no, trap="SHORT_PAYMENT")
                traps.append({"type": "SHORT_PAYMENT", "ref": no})
        # unexplained receipt: money in, no invoice. Unrecorded sale? loan? owner? Must be asked, never guessed.
        if r.random() < 0.5:
            amt = money(r.randrange(15000, 90000, 1000))
            bank_line(r.randint(3, days), f"UPI CR {r.choice(['RAVI', 'KIRAN', 'DEEPAK', 'ANITA'])}@okbank {r.randint(10**9, 10**10)}", credit=amt,
                      account=None, ref=None, trap="UNEXPLAINED_RECEIPT")
            traps.append({"type": "UNEXPLAINED_RECEIPT", "amount": d2s(amt)})

        # ---- purchase bills
        bill_specs = []
        for _ in range(r.randint(2, 4)):
            bill_specs.append(r.choice([v for v in self.vendors if v["type"] in ("goods", "contractor")]))
        if r.random() < 0.6: bill_specs.append(next(v for v in self.vendors if v["type"] == "caterer"))
        if r.random() < 0.5: bill_specs.append(next(v for v in self.vendors if v["type"] == "software"))
        made = []
        for v in bill_specs:
            no = f"{''.join(r.choice(string.ascii_uppercase) for _ in range(2))}-{r.randint(1000, 9999)}"
            taxable = money(r.randrange(8000, 95000, 100)) if v["type"] != "caterer" else money(r.randrange(3000, 12000, 50))
            brate = Decimal(5) if v["type"] == "caterer" else Decimal(18)
            tax = split_tax(taxable, brate, v["gstin"][:2], self.state)
            total = taxable + sum(tax.values())
            gstin = v["gstin"]
            truth = {"vendor": v["name"], "gstin": gstin, "invoice_no": no, "date": dt(r.randint(1, 22)).isoformat(), "taxable": d2s(taxable),
                     **{k: d2s(x) for k, x in tax.items()}, "total": d2s(total), "account": v["account"], "itc": "ELIGIBLE", "traps": []}
            if v["type"] == "caterer":
                truth["itc"] = "BLOCKED"; truth["traps"].append("BLOCKED_ITC")
            elif r.random() < 0.12:
                truth["gstin"] = gstin = fake_gstin(r, gstin[:2], valid=False)
                truth["itc"] = "HOLD"; truth["traps"].append("INVALID_GSTIN")
            in_2b = r.random() > 0.15
            if truth["itc"] == "ELIGIBLE" and not in_2b:
                truth["itc"] = "HOLD"; truth["traps"].append("NOT_IN_GSTR2B")
            if in_2b and truth["itc"] != "HOLD":
                gstr2b.append({"supplier_gstin": gstin, "invoice_no": no, "date": truth["date"], "taxable": d2s(taxable), **{k: d2s(x) for k, x in tax.items()}})
            elif in_2b and "INVALID_GSTIN" in truth["traps"]:
                gstr2b.append({"supplier_gstin": v["gstin"], "invoice_no": no, "date": truth["date"], "taxable": d2s(taxable), **{k: d2s(x) for k, x in tax.items()}})
            made.append((v, truth))
            for t in truth["traps"]:
                traps.append({"type": t, "ref": no})
            # paid in the month (most of the time)
            if r.random() < 0.8:
                pay = total
                tds_needed = v["type"] == "contractor" and tds_194c_due(taxable, self.contractor_paid_fy)
                if v["type"] == "contractor":
                    self.contractor_paid_fy += taxable
                trap = "TDS_NOT_DEDUCTED" if tds_needed else None
                bank_line(r.randint(8, days), f"NEFT DR-{v['name'].upper()}-{no}", debit=pay, account="2100", ref=no, trap=trap)
                if trap:
                    traps.append({"type": "TDS_NOT_DEDUCTED", "ref": no})
        # duplicate bill: the same bill sent twice
        dup = None
        if made and r.random() < 0.4:
            dup = r.choice(made)
            traps.append({"type": "DUPLICATE_BILL", "ref": dup[1]["invoice_no"]})
        # payment with no bill at all
        if r.random() < 0.45:
            v = r.choice([x for x in self.vendors if x["type"] in ("goods", "contractor")])
            amt = money(r.randrange(5000, 40000, 100))
            bank_line(r.randint(5, days), f"NEFT DR-{v['name'].upper()}-ADV", debit=amt, account="2100", ref=None, trap="MISSING_BILL")
            traps.append({"type": "MISSING_BILL", "amount": d2s(amt), "vendor": v["name"]})

        # ---- direct bank lines
        bank_line(2, f"NEFT DR-{self.landlord}-RENT {date(y, m, 1):%b%y}".upper(), debit=self.rent, account="6100")
        for e in self.staff:
            bank_line(r.choice([30, 31, 1]) if m != 4 else 30, f"SALARY NEFT {e} {r.randint(1000, 9999)}", debit=self.salary[e], account="6200")
        for acc, merchants in DIRECT.items():
            for _ in range(r.randint(1, 2)):
                merchant = self.recurring_novel.get(acc) if (merchants["novel"] and r.random() < 0.35) else r.choice(merchants["known"])
                if self.hard and acc in HARD_MERCHANTS and r.random() < 0.3:
                    merchant = r.choice(HARD_MERCHANTS[acc])
                if acc == "6700":
                    amt = money(r.choice([59, 118, 236]))
                    bank_line(r.randint(25, days), merchant, debit=amt, account=acc)
                else:
                    amt = money(r.randrange(400, 9000, 10))
                    bank_line(r.randint(1, days), f"UPI/DR/{r.randint(10**11, 10**12)}/{merchant}/{r.choice(['okaxis', 'ybl', 'paytm'])}", debit=amt, account=acc)
        if self.prev_gst_cash and self.prev_gst_cash > 0:
            bank_line(r.randint(15, 20), f"GST CHALLAN CPIN {r.randint(10**13, 10**14)}", debit=self.prev_gst_cash, account="2300")
        bank_line(5, f"ACH D- TP ACH {r.choice(['FINSERV', 'CAPFIRST'])}-LOAN EMI {r.randint(10**6, 10**7)}", debit=money(r.choice([12500, 18750])), account="2500")
        if m == 6:
            bank_line(30, "INT.PD:SB ACCOUNT QTR", credit=money(r.randrange(800, 3000, 1)), account="4200")
        bank_line(r.randint(1, days), f"ATM WDL {r.randint(100000, 999999)} {r.choice(['ANDHERI', 'KORAMANGALA', 'T NAGAR'])}", debit=money(r.choice([5000, 10000])), account="1100")
        if r.random() < 0.45:
            p = r.choice(PERSONAL)
            amt = money(r.randrange(8000, 60000, 500))
            bank_line(r.randint(3, days), f"UPI/DR/{r.randint(10**11, 10**12)}/{p}/okhdfc", debit=amt, account="3200", trap="PERSONAL_EXPENSE")
            traps.append({"type": "PERSONAL_EXPENSE", "amount": d2s(amt)})

        bank.sort(key=lambda b: (b["date"], b["narration"]))
        for b in bank:
            self.balance += b["credit"] - b["debit"]
            b["balance"] = self.balance

        # ---- expected GST (truth)
        out = {"igst": Decimal(0), "cgst": Decimal(0), "sgst": Decimal(0)}
        for s in sales:
            for h in out: out[h] += Decimal(s[h])
        itc = {"igst": Decimal(0), "cgst": Decimal(0), "sgst": Decimal(0)}
        for _, t in made:
            if t["itc"] == "ELIGIBLE":
                for h in itc: itc[h] += Decimal(t[h])
        so = gst_set_off(out, itc)
        self.prev_gst_cash = sum(so["cash_payable"].values())

        # ---- write the client's files
        os.makedirs(outdir, exist_ok=True); os.makedirs(os.path.join(outdir, "bills"), exist_ok=True)
        with open(os.path.join(outdir, "bank.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["Txn Date", "Narration", "Withdrawal", "Deposit", "Balance"])
            for b in bank:
                w.writerow([b["date"].strftime("%d/%m/%Y"), b["narration"], d2s(b["debit"]) if b["debit"] else "", d2s(b["credit"]) if b["credit"] else "", d2s(b["balance"])])
        jsonio.save(sales, os.path.join(outdir, "sales.json"), indent=1)
        jsonio.save({"gstin": self.gstin, "period": f"{m:02d}{y}", "b2b": gstr2b}, os.path.join(outdir, "gstr2b.json"), indent=1)
        files = [(t, f"bill_{i + 1:02d}.txt") for i, (_, t) in enumerate(made)]
        if dup:
            files.append((dup[1], f"bill_{len(made) + 1:02d}_resent.txt"))
        bill_truth = []
        for t, fname in files:
            with open(os.path.join(outdir, "bills", fname), "w", encoding="utf-8") as f:
                f.write(render_bill(r, t, self.name, self.gstin, self.hard))
            bill_truth.append({"file": fname, **t, "duplicate": fname.endswith("_resent.txt")})
        with open(os.path.join(outdir, "note.txt"), "w", encoding="utf-8") as f:
            f.write(r.choice(["Hi, sending this month's papers. Some bills are photos, sorry.",
                              "All bills attached. Let me know if anything is missing.",
                              "Busy month. Please file GST on time this time!"]) + "\n")

        os.makedirs(truthdir, exist_ok=True)
        truth = {"client": self.cid, "period": f"{y}-{m:02d}",
                 "bank": [{"date": b["date"].isoformat(), "narration": b["narration"], "debit": d2s(b["debit"]), "credit": d2s(b["credit"]),
                           "account": b["truth_account"], "ref": b["truth_ref"], "trap": b["trap"]} for b in bank],
                 "bills": bill_truth, "traps": traps,
                 "gst": {"output": {k: d2s(v) for k, v in out.items()}, "itc": {k: d2s(v) for k, v in itc.items()},
                         "cash_payable": {k: str(v) for k, v in so["cash_payable"].items()}}}
        jsonio.save(truth, os.path.join(truthdir, f"{y}-{m:02d}.json"), indent=1)


def hard_narration(r: random.Random, narr: str) -> str:
    """Other banks' statement formats for the same transaction."""
    m = re.match(r"UPI/DR/(\d+)/([^/]+)/(\w+)", narr)
    if m:
        return r.choice([f"UPI-{m.group(2)}-{m.group(2).split()[0].lower()}@{m.group(3)}-{m.group(1)}-PAYMENT FROM PHONE",
                         f"POS 4{r.randint(10**6, 10**7)}XXXX{r.randint(1000, 9999)} {m.group(2)}"])
    m = re.match(r"NEFT CR-\w+-(.+?)-(.+)", narr)
    if m:
        return f"BY TRANSFER-NEFT*{r.choice(['HDFC0000123', 'ICIC0000456'])}*N{r.randint(10**6, 10**7)}*{m.group(1)}"
    m = re.match(r"NEFT DR-(.+?)-(.+)", narr)
    if m and "RENT" not in narr:
        return f"TO TRANSFER-NEFT*{r.choice(['SBIN0000789', 'UTIB0000321'])}*{m.group(2)}*{m.group(1)}"
    return narr


def ocr_noise(r: random.Random, lines: list[str]) -> list[str]:
    """What a phone photo of a bill gives after OCR: a dropped line, letters misread inside labels, odd spacing."""
    out = []
    for l in lines:
        if l.startswith("Description") and r.random() < 0.3:
            continue  # line lost in the photo
        if r.random() < 0.25 and not any(ch.isdigit() for ch in l[:3]):
            l = l.replace("l", "1", 1) if r.random() < 0.5 else l.replace("o", "0", 1)
        if r.random() < 0.2:
            l = l.replace(":", " :", 1)
        out.append(l)
    return out


def render_bill(r: random.Random, t: dict, buyer: str, buyer_gstin: str, hard: bool = False) -> str:
    """A purchase bill as text, in one of several layouts, the way OCR returns it: inconsistent labels and spacing."""
    d = date.fromisoformat(t["date"])
    date_s = r.choice([d.strftime("%d/%m/%Y"), d.strftime("%d-%b-%y"), d.strftime("%d.%m.%Y")])
    fmt = lambda x: r.choice([f"{Decimal(x):,.2f}", f"{Decimal(x):.2f}", f"Rs. {Decimal(x):,.2f}"])
    item = {"6800": "Professional services - design / development work", "5100": "Goods as per challan (assorted items)",
            "6600": "Lunch catering for staff - 22 plates", "6400": "Annual software licence - PixelForge Pro"}[t["account"]]
    lab_inv = r.choice(["Invoice No", "Inv No.", "Bill #", "Tax Invoice No:"])
    lab_g = r.choice(["GSTIN", "GSTIN/UIN", "GST No"])
    lines = [r.choice(["TAX INVOICE", "Tax Invoice", "INVOICE"]), t["vendor"].upper(), f"{lab_g}: {t['gstin']}",
             f"{lab_inv} {t['invoice_no']}   Date: {date_s}", f"Bill to: {buyer}  GSTIN {buyer_gstin}", "",
             f"Description: {item}", f"Taxable value      {fmt(t['taxable'])}"]
    if Decimal(t["igst"]) > 0:
        lines.append(f"IGST                {fmt(t['igst'])}")
    else:
        lines += [f"CGST                {fmt(t['cgst'])}", f"SGST                {fmt(t['sgst'])}"]
    lines += [f"{r.choice(['Total', 'Grand Total', 'Amount Payable'])}       {fmt(t['total'])}", "", "Thank you for your business"]
    if hard:
        lines = ocr_noise(r, lines)
    return "\n".join(lines) + "\n"


def generate(out: str, n: int, seed: int, hard: bool = False) -> list[dict]:
    rng = random.Random(seed)
    clients = []
    names = rng.sample(FIRST, n)
    for i in range(n):
        kind = ["agency", "trader", "boutique"][i % 3]
        state = rng.choice(["27", "29", "33"])
        cid = f"C{seed:02d}{i + 1:03d}"
        b = Builder(rng, cid, kind, f"{names[i]} {rng.choice(KINDS[kind])}", state, hard)
        clients.append({"id": cid, "name": b.name, "kind": kind, "gstin": b.gstin, "state": state, "plan": rng.choice(["Starter", "Growth"])})
        for y, m in MONTHS:
            b.month(y, m, os.path.join(out, "clients", cid, f"{y}-{m:02d}"), os.path.join(out, "truth", cid))
    jsonio.save(clients, os.path.join(out, "clients.json"), indent=1)
    return clients


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", default="data/demo"); a.add_argument("--clients", type=int, default=12); a.add_argument("--seed", type=int, default=7)
    a.add_argument("--hard", action="store_true", help="other bank formats, unseen merchants, OCR damage on bills")
    o = a.parse_args()
    cs = generate(o.out, o.clients, o.seed, o.hard)
    print(f"{len(cs)} fictional clients x {len(MONTHS)} months written to {o.out}")
