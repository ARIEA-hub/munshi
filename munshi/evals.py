"""Evaluation: run the firm over every client-month of a synthetic dataset and score it against the hidden truth.

For each client, months run in order. After each run a simulated person answers the open questions from the truth file
(as a real reviewer, client and partner would), so the firm can learn. Reported:

  - autonomy: share of bank lines booked with no person, and how often those were right
  - false-auto rate: lines booked with no person and WRONG (the dangerous number)
  - trap recall / precision: planted problems found, and alarms that were not real
  - bill reading accuracy, field by field
  - GST cash payable exact to the rupee, before any person touched it
  - people load: questions per client-month by who answers, and how it falls month to month as the firm learns

    python -m munshi.evals --data data/test --out reports
"""
from __future__ import annotations

from . import jsonio

import argparse, json, os, shutil, statistics, time
from collections import Counter, defaultdict
from decimal import Decimal

from .firm import Firm

TRAP_TO_KIND = {"SHORT_PAYMENT": "SHORT_PAYMENT", "UNEXPLAINED_RECEIPT": "UNEXPLAINED_RECEIPT", "TDS_NOT_DEDUCTED": "TDS_NOT_DEDUCTED",
                "DUPLICATE_BILL": "DUPLICATE_BILL", "MISSING_BILL": "MISSING_BILL", "INVALID_GSTIN": "INVALID_GSTIN",
                "NOT_IN_GSTR2B": "NOT_IN_GSTR2B", "PERSONAL_EXPENSE": "PERSONAL_EXPENSE", "BLOCKED_ITC": None}
FIELDS = ["vendor", "gstin", "invoice_no", "date", "taxable", "total"]


def simulated_answer(q, truth):
    truth_bank = truth["bank"]
    if q["kind"] == "EXTRACTION_FAILED":  # the reviewer types the bill in from the photo
        t = next((b for b in truth["bills"] if b["file"] == q["ref"]), None)
        return {k: t[k] for k in ("vendor", "gstin", "invoice_no", "date", "taxable", "igst", "cgst", "sgst", "total", "account")} if t else None
    if q["kind"] == "BILL_CATEGORY":  # the reviewer looks at the photo and says what was bought
        t = next((b for b in truth["bills"] if b["file"] == q["id"].split(":", 1)[1]), None)
        return t["account"] if t else None
    if q["mode"] == "info" or q["kind"] == "INPUT_PROBLEM":
        return None
    if q["kind"] in ("UNKNOWN_CATEGORY", "PERSONAL_EXPENSE"):
        return truth_bank[q["line"]]["account"]
    if q["kind"] == "UNEXPLAINED_RECEIPT":
        return "3100"  # the owner put in their own money
    return "noted"


def score_month(res, truth, m):
    tb = truth["bank"]
    qs_by_line = defaultdict(list)
    for q in res["questions"]:
        if q.get("line") is not None and q["kind"] not in ("TDS_NOT_DEDUCTED",):
            qs_by_line[q["line"]].append(q)
    for ln, t in zip(res["bank"], tb):
        assert ln["narration"] == t["narration"], "bank lines out of step with truth"
        m["lines"] += 1
        if qs_by_line.get(ln["idx"]):
            m["escalated"] += 1
            if t["account"] and ln.get("account") == t["account"]:
                m["suggestion_right"] += 1
        else:
            m["auto"] += 1
            if ln["account"] == t["account"]:
                m["auto_right"] += 1
            else:
                m["auto_wrong"] += 1
                m["errors"].append(f"{truth['client']} {truth['period']} line {ln['idx']}: '{ln['narration']}' booked {ln['account']} via {ln['how']}, truth {t['account']}")
    # traps
    found = set()
    for trap in truth["traps"]:
        kind = TRAP_TO_KIND[trap["type"]]
        m["traps"][trap["type"]][1] += 1
        if kind is None:  # blocked credit: checked on the bill itself
            hit = any(b.get("invoice_no") == trap["ref"] and b.get("itc") == "BLOCKED" for b in res["bills"])
        else:
            cands = [i for i, q in enumerate(res["questions"]) if q["kind"] == kind and i not in found and
                     ((trap.get("ref") and q.get("ref") == trap["ref"]) or (trap.get("amount") and q.get("amount") and Decimal(q["amount"]) == Decimal(trap["amount"])))]
            hit = bool(cands)
            if hit:
                found.add(cands[0])
        if hit:
            m["traps"][trap["type"]][0] += 1
        else:
            m["errors"].append(f"{truth['client']} {truth['period']} MISSED {trap}")
    for i, q in enumerate(res["questions"]):
        if q["kind"] in TRAP_TO_KIND.values() and i not in found:
            m["false_alarms"] += 1
            m["errors"].append(f"{truth['client']} {truth['period']} FALSE ALARM {q['kind']}: {q['title']}")
    # bills
    by_file = {b["file"]: b for b in res["bills"]}
    for tbill in truth["bills"]:
        b = by_file.get(tbill["file"], {})
        for f in FIELDS:
            m["bill_fields"][1] += 1
            got, want = b.get(f), tbill[f]
            ok = (str(got).lower() == str(want).lower()) if f not in ("taxable", "total") else (got is not None and Decimal(got) == Decimal(want))
            m["bill_fields"][0] += ok
        if not tbill["duplicate"]:
            m["itc_status"][1] += 1
            m["itc_status"][0] += b.get("itc") == tbill["itc"]
    # GST
    m["gst_months"] += 1
    got = sum(int(v) for v in res["gstr3b"]["cash_payable"].values()); want = sum(int(v) for v in truth["gst"]["cash_payable"].values())
    m["gst_over"] = m.get("gst_over", 0) + (got > want)
    m["gst_under"] = m.get("gst_under", 0) + (got < want)
    if res["gstr3b"]["cash_payable"] == truth["gst"]["cash_payable"]:
        m["gst_exact"] += 1
    else:
        m["errors"].append(f"{truth['client']} {truth['period']} GST {res['gstr3b']['cash_payable']} vs truth {truth['gst']['cash_payable']}")
    m["balanced"] += res["trial_balance"]["balanced"]
    m["checks_passed"] += all(c["passed"] for c in res["review"]["checks"])


def run(data, workspace, learn=True, use_llm=False, label=""):
    shutil.rmtree(workspace, ignore_errors=True)
    firm = Firm(data, workspace, use_llm=use_llm, learn=learn)
    m = {"lines": 0, "auto": 0, "auto_right": 0, "auto_wrong": 0, "escalated": 0, "suggestion_right": 0, "false_alarms": 0,
         "traps": defaultdict(lambda: [0, 0]), "bill_fields": [0, 0], "itc_status": [0, 0], "gst_months": 0, "gst_exact": 0,
         "balanced": 0, "checks_passed": 0, "errors": []}
    mf = {k: (v.copy() if isinstance(v, list) else v) for k, v in m.items()}
    mf["traps"] = defaultdict(lambda: [0, 0]); mf["errors"] = []
    people = defaultdict(lambda: Counter())
    by_month_index = defaultdict(list)
    secs, ready_after = [], 0
    t0 = time.time()
    for cid in sorted(firm.clients):
        for k, period in enumerate(firm.periods(cid)):
            truth = jsonio.load(os.path.join(data, "truth", cid, f"{period}.json"))
            res = firm.run_month(cid, period)
            secs.append(res["seconds"])
            score_month(res, truth, m)
            decide = [q for q in res["questions"] if q["status"] == "open"]
            for q in decide:
                people[q["audience"]][k] += 1
            by_month_index[k].append(len([q for q in decide if q["kind"] == "UNKNOWN_CATEGORY"]))
            # people answer; the firm re-runs and learns
            tried = set()
            while True:  # answering one question can settle others (a learned rule books the same merchant elsewhere)
                q = next((q for q in res["questions"] if q["status"] == "open" and q["id"] not in tried), None)
                if q is None:
                    break
                tried.add(q["id"])
                a = simulated_answer(q, truth)
                if a:
                    res = firm.answer(cid, period, q["id"], a, by="simulated")
            score_month(res, truth, mf)  # the same month again, after people answered
            if res["status"] == "Ready for partner sign-off":
                ready_after += 1
                firm.sign_off(cid, period, by="simulated partner")
    n = m["gst_months"]
    traps_found = sum(v[0] for v in m["traps"].values()); traps_all = sum(v[1] for v in m["traps"].values())
    alarms = sum(1 for _ in m["errors"] if "FALSE ALARM" in _)
    out = {
        "label": label, "data": data, "learn": learn, "llm": use_llm, "client_months": n, "bank_lines": m["lines"],
        "autonomy_rate": m["auto"] / m["lines"], "auto_accuracy": m["auto_right"] / max(1, m["auto"]),
        "false_auto_rate": m["auto_wrong"] / m["lines"], "escalated_rate": m["escalated"] / m["lines"],
        "suggestion_accuracy_on_escalated": m["suggestion_right"] / max(1, m["escalated"]),
        "trap_recall": traps_found / max(1, traps_all), "trap_precision": traps_found / max(1, traps_found + alarms),
        "traps": {k: {"found": v[0], "planted": v[1]} for k, v in sorted(m["traps"].items())},
        "bill_field_accuracy": m["bill_fields"][0] / max(1, m["bill_fields"][1]),
        "itc_status_accuracy": m["itc_status"][0] / max(1, m["itc_status"][1]),
        "gst_exact_rate": m["gst_exact"] / n, "gst_exact_after_people": mf["gst_exact"] / n,
        "gst_overstated_months": m.get("gst_over", 0), "gst_understated_months": m.get("gst_under", 0),
        "trap_recall_after_people": sum(v[0] for v in mf["traps"].values()) / max(1, traps_all),
        "itc_status_after_people": mf["itc_status"][0] / max(1, mf["itc_status"][1]), "books_balanced_rate": m["balanced"] / n, "partner_checks_pass_rate": m["checks_passed"] / n,
        "signed_off_after_answers_rate": ready_after / n,
        "questions_per_client_month": {aud: sum(c.values()) / n for aud, c in people.items()},
        "unknown_category_questions_by_month": {f"month {k + 1}": statistics.mean(v) for k, v in sorted(by_month_index.items())},
        "seconds_per_client_month": statistics.mean(secs), "wall_seconds": round(time.time() - t0, 1),
        "audit_chain_intact": firm.audit.verify(firm.audit.entries)[0],
        "llm_calls": getattr(firm.llm, "calls", 0), "llm_tokens": [getattr(firm.llm, "input_tokens", 0), getattr(firm.llm, "output_tokens", 0)],
        "errors_sample": m["errors"][:40], "error_count": len(m["errors"]),
    }
    return out


def to_markdown(results):
    pct = lambda x: f"{100 * x:.1f}%"
    cols = [r["label"] for r in results]
    rows = [("Client-months", lambda r: str(r["client_months"])), ("Bank lines", lambda r: str(r["bank_lines"])),
            ("Booked with no person", lambda r: pct(r["autonomy_rate"])), ("...of which correct", lambda r: pct(r["auto_accuracy"])),
            ("Booked wrong with no person (false-auto)", lambda r: pct(r["false_auto_rate"])),
            ("Planted problems found, before any person (recall)", lambda r: pct(r["trap_recall"])), ("Alarms that were real (precision)", lambda r: pct(r["trap_precision"])),
            ("Bill fields read correctly", lambda r: pct(r["bill_field_accuracy"])), ("Input-credit status correct", lambda r: pct(r["itc_status_accuracy"])),
            ("GST payable exact to the rupee, before any person", lambda r: pct(r["gst_exact_rate"])),
            ("...months where tax came out too LOW, before any person (unsafe)", lambda r: str(r["gst_understated_months"])),
            ("...months where tax came out too high (credit held until confirmed)", lambda r: str(r["gst_overstated_months"])),
            ("GST payable exact to the rupee, after people answered", lambda r: pct(r["gst_exact_after_people"])),
            ("Input-credit status correct, after people answered", lambda r: pct(r["itc_status_after_people"])),
            ("Planted problems found, after people answered", lambda r: pct(r["trap_recall_after_people"])), ("Books balance", lambda r: pct(r["books_balanced_rate"])),
            ("Partner checks pass", lambda r: pct(r["partner_checks_pass_rate"])), ("Signed off after people answered", lambda r: pct(r["signed_off_after_answers_rate"])),
            ("Category questions, month 1", lambda r: f"{r['unknown_category_questions_by_month'].get('month 1', 0):.2f}"),
            ("Category questions, month 3", lambda r: f"{r['unknown_category_questions_by_month'].get('month 3', 0):.2f}"),
            ("Questions for people per client-month", lambda r: f"{sum(r['questions_per_client_month'].values()):.1f}"),
            ("...for the firm reviewer", lambda r: f"{r['questions_per_client_month'].get('Firm reviewer', 0):.1f}"),
            ("...for the client", lambda r: f"{r['questions_per_client_month'].get('Client', 0):.1f}"),
            ("...for the partner", lambda r: f"{r['questions_per_client_month'].get('Partner', 0):.1f}"),
            ("Seconds per client-month", lambda r: f"{r['seconds_per_client_month']:.2f}"), ("Audit chain intact", lambda r: "yes" if r["audit_chain_intact"] else "NO")]
    md = ["| Metric | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
    md += [f"| {name} | " + " | ".join(f(r) for r in results) + " |" for name, f in rows]
    md += ["", "Planted problems by type (found / planted):", "", "| Type | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
    for t in sorted(results[0]["traps"]):
        md.append(f"| {t} | " + " | ".join(f"{r['traps'][t]['found']} / {r['traps'][t]['planted']}" for r in results) + " |")
    return "\n".join(md)


if __name__ == "__main__":
    from .llm import Claude
    a = argparse.ArgumentParser()
    a.add_argument("--data", default="data/test"); a.add_argument("--out", default="reports")
    a.add_argument("--llm", action="store_true", help="also run with Claude (needs ANTHROPIC_API_KEY)")
    o = a.parse_args()
    os.makedirs(o.out, exist_ok=True)
    name = os.path.basename(o.data.rstrip("/\\"))
    results = [run(o.data, f"work/eval-{name}-nolearn", learn=False, label="Without learning"),
               run(o.data, f"work/eval-{name}-learn", learn=True, label="Munshi (learns from answers)")]
    if o.llm and Claude.available():
        results.append(run(o.data, f"work/eval-{name}-claude", learn=True, use_llm=True, label="Munshi + Claude"))
    jsonio.save(results, os.path.join(o.out, f"eval-{name}.json"), indent=1)
    md = to_markdown(results)
    open(os.path.join(o.out, f"eval-{name}.md"), "w", encoding="utf-8").write(f"# Evaluation on {o.data}\n\n{md}\n")
    print(md)
    for r in results:
        print(f"\n{r['label']}: {r['error_count']} scored misses; first few:")
        for e in r["errors_sample"][:12]:
            print("  ", e)
