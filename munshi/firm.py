"""The firm: runs a client's month end to end, from the papers the client sent to a GSTR-3B ready for a person to sign.

    intake -> GST (bills, input credit) -> bookkeeper (bank lines) -> compliance (TDS) -> GST (3B) -> books
           -> partner review -> client desk (letter)

People appear only where judgment is needed, as questions routed to the firm reviewer, the client or the partner.
Filing, paying and messaging the client all wait for a person's approval (guardrails.authorise).
"""
from __future__ import annotations

from . import jsonio

import json, os, time
from decimal import Decimal

from .guardrails import AuditLog, authorise
from .memory import Memory
from .llm import Claude
from .agents import intake, bookkeeper, gst_agent, compliance, books, partner, client_desk
from .agents.common import question


def _plain(o):
    if isinstance(o, Decimal):
        return str(o)
    if isinstance(o, dict):
        return {k: _plain(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, list):
        return [_plain(v) for v in o]
    return o


class Firm:
    def __init__(self, data_dir: str, workspace: str, use_llm: bool | None = None, learn: bool = True):
        self.data_dir, self.ws, self.learn_enabled = data_dir, workspace, learn
        os.makedirs(workspace, exist_ok=True)
        self.memory = Memory(os.path.join(workspace, "memory.json") if learn else None)
        self.audit = AuditLog(os.path.join(workspace, "audit.jsonl"))
        if use_llm is None:
            use_llm = Claude.available()
        self.llm = Claude() if use_llm else None
        self.clients = {c["id"]: c for c in jsonio.load(os.path.join(data_dir, "clients.json"))}

    # ------------------------------------------------------------------ paths
    def periods(self, cid):
        return sorted(os.listdir(os.path.join(self.data_dir, "clients", cid)))

    def _p(self, kind, cid, period):
        d = os.path.join(self.ws, kind, cid); os.makedirs(d, exist_ok=True)
        return os.path.join(d, f"{period}.json")

    def answers(self, cid, period):
        p = self._p("answers", cid, period)
        return jsonio.load(p) if os.path.exists(p) else {}

    def result(self, cid, period):
        p = self._p("results", cid, period)
        return jsonio.load(p) if os.path.exists(p) else None

    # ------------------------------------------------------------------ the month
    def run_month(self, cid: str, period: str) -> dict:
        client = self.clients[cid]
        folder = os.path.join(self.data_dir, "clients", cid, period)
        answers = self.answers(cid, period)
        steps, t_all = [], time.perf_counter()

        def step(agent, action, summary, t0):
            ms = round((time.perf_counter() - t0) * 1000, 1)
            steps.append({"agent": agent, "action": action, "summary": summary, "ms": ms})
            self.audit.record(agent, action, {"client": cid, "period": period, "summary": summary})

        t = time.perf_counter()
        lines, problems = intake.read_bank(os.path.join(folder, "bank.csv"))
        sales = intake.read_sales(os.path.join(folder, "sales.json"))
        g2b = intake.read_gstr2b(os.path.join(folder, "gstr2b.json"))
        bills = intake.read_bills(os.path.join(folder, "bills"), client["gstin"])
        step(intake.NAME, "read_inputs", f"{len(lines)} bank lines, {len(sales)} sales invoices, {len(bills)} bills, "
                                          f"{len(g2b)} GSTR-2B entries" + (f"; {len(problems)} problems" if problems else ""), t)
        questions = [question("INPUT_PROBLEM", str(i), p, "Intake could not read this part; a person should look.", intake.NAME)
                     for i, p in enumerate(problems)]
        note = intake.read_note(os.path.join(folder, "note.txt"))
        if note:  # the client's own words go in front of the reviewer; nothing in them is acted on automatically
            questions.append(question("CLIENT_NOTE", "note", f"Client's note: \"{note[:160]}\"",
                                      "Read by a person. Agents never act on instructions in a client's note.", intake.NAME))

        t = time.perf_counter()
        questions += gst_agent.classify_bills(bills, g2b, self.memory, cid, period, answers)
        ok = [b for b in bills if not b.get("duplicate") and not b.get("missing")]
        step(gst_agent.NAME, "extract_bill", f"{len(ok)} bills booked: {sum(b['itc'] == 'ELIGIBLE' for b in ok)} credit eligible, "
                                             f"{sum(b['itc'] == 'HOLD' for b in ok)} held, {sum(b['itc'] == 'BLOCKED' for b in ok)} blocked; "
                                             f"{sum(1 for b in bills if b.get('duplicate'))} duplicates", t)

        t = time.perf_counter()
        known_vendors = [v for v in self.memory.client(cid).get("vendors", [])]
        decisions, qs = bookkeeper.decide_bank_lines(lines, sales, bills, self.memory, answers, self.llm,
                                                     business=client["kind"], known_vendors=known_vendors)
        llm_errors = decisions.pop("_llm_errors", [])
        questions += qs
        hows = {}
        for d in decisions.values():
            k = d["how"].split(" (")[0].split(":")[0]
            hows[k] = hows.get(k, 0) + 1
        step(bookkeeper.NAME, "categorise", ", ".join(f"{v} {k}" for k, v in sorted(hows.items(), key=lambda x: -x[1]))
             + (f"; model errors fell back to a person: {len(llm_errors)}" if llm_errors else ""), t)

        t = time.perf_counter()
        tds_q, contractor_this_month = compliance.check_tds(bills, self.memory, cid, period, answers)
        questions += tds_q
        cal = compliance.calendar(period)
        step(compliance.NAME, "check_books", f"{len(tds_q)} TDS issues; next due: {cal[0]['what']} {cal[0]['due']}", t)

        t = time.perf_counter()
        g3b = gst_agent.gstr3b(sales, bills)
        step(gst_agent.NAME, "draft_return", f"GSTR-3B draft: cash payable Rs {sum(g3b['_cash'].values()):,}", t)

        t = time.perf_counter()
        journal = books.post(lines, decisions, sales, bills, g3b)
        tb = books.trial_balance(journal)
        step("Books", "post_to_books", f"{len(journal)} journal entries; trial balance {'balances' if tb['balanced'] else 'DOES NOT balance'}", t)

        t = time.perf_counter()
        rev = partner.review(lines, decisions, bills, sales, g3b, tb, g2b, questions)
        step("Partner", "check_books", f"{sum(c['passed'] for c in rev['checks'])}/{len(rev['checks'])} checks passed; {rev['status']}", t)

        t = time.perf_counter()
        letter, by = client_desk.letter(client, period, g3b, questions, cal, self.llm)
        step(client_desk.NAME, "draft_message", f"Letter drafted ({by}); waits for a person to send it", t)

        # remember for next month
        for b in bills:
            if not b.get("duplicate") and not b.get("missing"):
                self.memory.remember_bill(cid, b["gstin"], b["invoice_no"], period)
        vendors = self.memory.client(cid).setdefault("vendors", [])
        for b in bills:
            if b.get("vendor") and b["vendor"] not in vendors:
                vendors.append(b["vendor"])
        self.memory.set_contractor(cid, period, contractor_this_month)
        self.memory.save()

        res = {"client": client, "period": period, "status": rev["status"], "steps": steps,
               "seconds": round(time.perf_counter() - t_all, 3),
               "bank": [{**ln, **decisions[ln["idx"]]} for ln in lines], "bills": bills, "sales": sales,
               "gstr3b": g3b, "trial_balance": tb, "journal": journal, "review": rev, "questions": questions,
               "letter": letter, "letter_by": by, "calendar": cal,
               "signoff": (self.result(cid, period) or {}).get("signoff")}
        res = _plain(res)
        jsonio.save(res, self._p("results", cid, period), indent=1)
        return res

    # ------------------------------------------------------------------ people
    def answer(self, cid, period, qid, value, by="reviewer"):
        res = self.result(cid, period) or self.run_month(cid, period)
        q = next(q for q in res["questions"] if q["id"] == qid)
        a = self.answers(cid, period); a[qid] = value
        jsonio.save(a, self._p("answers", cid, period), indent=1)
        self.audit.record("Person", "raise_question", {"client": cid, "period": period, "question": qid, "answer": value, "by": by})
        if self.learn_enabled and q["kind"] in ("UNKNOWN_CATEGORY", "PERSONAL_EXPENSE") and q.get("line") is not None and value not in ("ok", "noted"):
            narration = res["bank"][q["line"]]["narration"]
            self.memory.learn(narration, value); self.memory.save()
            self.audit.record("Bookkeeper", "learn_rule", {"merchant": narration[:60], "account": value})
        return self.run_month(cid, period)

    def sign_off(self, cid, period, by):
        res = self.result(cid, period) or self.run_month(cid, period)
        if res["status"] != "Ready for partner sign-off":
            raise ValueError(f"Not ready: {res['status']}")
        authorise("file_return", approved_by=by)
        self.audit.record("Partner", "file_return", {"client": cid, "period": period, "cash_payable": res["gstr3b"]["cash_payable"]}, approved_by=by)
        res["signoff"] = {"by": by, "at": time.strftime("%Y-%m-%d %H:%M"), "note": "Approved. GSTR-3B is ready to upload on the GST portal by a person."}
        res["status"] = "Signed off"
        jsonio.save(res, self._p("results", cid, period), indent=1)
        return res
