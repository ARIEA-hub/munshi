"""Web app for the firm: python -m munshi.server, then open http://127.0.0.1:8000

Standard library only. Serves the dashboard and a small JSON API over the Firm.
"""
from __future__ import annotations

import glob, json, os, shutil, sys, threading, traceback
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from . import jsonio, synth
from .firm import Firm
from .rules import ACCOUNTS
from .guardrails import AuditLog

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# MUNSHI_DATA picks another dataset, e.g. a held-out test set: MUNSHI_DATA=data/test python -m munshi.server
DATA = os.path.abspath(os.environ.get("MUNSHI_DATA") or os.path.join(ROOT, "data", "demo"))
WORK = os.path.join(ROOT, "work", os.path.basename(DATA.rstrip("/\\")))
STATIC = os.path.join(ROOT, "static")
LOCK = threading.Lock()
FIRM: Firm | None = None


def firm() -> Firm:
    global FIRM
    if FIRM is None:
        if not os.path.exists(os.path.join(DATA, "clients.json")):
            synth.generate(DATA, 6, seed=7)
        FIRM = Firm(DATA, WORK)
    return FIRM


def state():
    f = firm()
    clients, waiting, months, done = [], 0, 0, 0
    for cid, c in sorted(f.clients.items()):
        ms = []
        for p in f.periods(cid):
            r = f.result(cid, p)
            months += 1
            if r:
                open_q = [q for q in r["questions"] if q["status"] == "open"]
                waiting += len(open_q)
                done += r["status"] == "Signed off"
                ms.append({"period": p, "status": r["status"], "open": len(open_q), "cash": sum(int(v) for v in r["gstr3b"]["cash_payable"].values())})
            else:
                ms.append({"period": p, "status": "Not started", "open": 0, "cash": None})
        clients.append({**c, "months": ms})
    return {"clients": clients, "accounts": {k: v[0] for k, v in ACCOUNTS.items()}, "llm": f.llm is not None,
            "totals": {"clients": len(clients), "client_months": months, "waiting_questions": waiting, "signed_off": done}}


def evals():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "reports", "eval-*.json")), key=lambda p: ("hard" in p, p)):
        out.append({"file": os.path.basename(p), "results": jsonio.load(p)})
    return out


def audit():
    f = firm()
    entries = []
    p = os.path.join(WORK, "audit.jsonl")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            entries = [json.loads(l) for l in fh if l.strip()]
    ok, bad = AuditLog.verify(entries)
    return {"intact": ok, "first_bad_entry": bad, "count": len(entries), "recent": entries[-60:][::-1]}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self._send(200, open(os.path.join(STATIC, "index.html"), "rb").read(), "text/html; charset=utf-8")
            if u.path.startswith("/static/"):
                p = os.path.normpath(os.path.join(STATIC, u.path[len("/static/"):]))
                if not p.startswith(STATIC) or not os.path.isfile(p):
                    return self._send(404, {"error": "not found"})
                ctype = {"js": "text/javascript", "css": "text/css", "svg": "image/svg+xml", "png": "image/png"}.get(p.rsplit(".", 1)[-1], "application/octet-stream")
                return self._send(200, open(p, "rb").read(), ctype)
            if u.path == "/api/state":
                return self._send(200, state())
            if u.path == "/api/month":
                return self._send(200, firm().result(q["client"], q["period"]) or {"status": "Not started"})
            if u.path == "/api/eval":
                return self._send(200, evals())
            if u.path == "/api/audit":
                return self._send(200, audit())
            return self._send(404, {"error": "not found"})
        except Exception as e:
            traceback.print_exc()
            return self._send(500, {"error": str(e)})

    def do_POST(self):
        u = urlparse(self.path)
        try:
            b = self._body()
            with LOCK:
                f = firm()
                if u.path == "/api/run":
                    if b.get("all"):
                        for cid in sorted(f.clients):
                            for p in f.periods(cid):
                                f.run_month(cid, p)
                        return self._send(200, state())
                    return self._send(200, f.run_month(b["client"], b["period"]))
                if u.path == "/api/answer":
                    return self._send(200, f.answer(b["client"], b["period"], b["qid"], b["value"], by=b.get("by", "reviewer")))
                if u.path == "/api/signoff":
                    return self._send(200, f.sign_off(b["client"], b["period"], by=b.get("by") or "Partner"))
                if u.path == "/api/approve_letter":
                    f.audit.record("Client desk", "send_client_message", {"client": b["client"], "period": b["period"]}, approved_by=b.get("by") or "Partner")
                    r = f.result(b["client"], b["period"]); r["letter_approved_by"] = b.get("by") or "Partner"
                    jsonio.save(r, f._p("results", b["client"], b["period"]))
                    return self._send(200, r)
                if u.path == "/api/reset":
                    global FIRM
                    FIRM = None
                    shutil.rmtree(WORK, ignore_errors=True)
                    return self._send(200, state())
            return self._send(404, {"error": "not found"})
        except ValueError as e:
            return self._send(409, {"error": str(e)})
        except Exception as e:
            traceback.print_exc()
            return self._send(500, {"error": str(e)})


def main():
    port = int(os.environ.get("PORT", sys.argv[1] if len(sys.argv) > 1 else 8000))
    firm()
    print(f"Munshi is open at http://127.0.0.1:{port}  (Claude {'on' if FIRM.llm else 'off: rules + memory only'})")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


if __name__ == "__main__":
    main()
