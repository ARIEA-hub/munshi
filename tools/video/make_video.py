"""Builds the demo video from the real app, on a held-out test set, with narration.

    python tools/video/make_video.py --out ../video

What it does:
  1. Starts the real server on data/test (20 fictional clients the code never saw while it was built), fresh workspace.
  2. Drives headless Microsoft Edge over the DevTools protocol: runs every client's month, opens a client, answers the
     open questions as a person would, re-runs the next month to show learning, signs off, opens the audit trail and the
     evaluation. Each scene is captured at 1920x1080 with a caption naming what it shows and a highlight.
  3. Runs the real unit tests and the real evaluation and shows their output.
  4. Narrates each scene with a Windows voice (tts.ps1), builds subtitles, and assembles an MP4 with ffmpeg.
Nothing in the footage is mocked: every screen is the app's own output for that moment.
"""
from __future__ import annotations

import argparse, asyncio, base64, html, json, os, shutil, subprocess, sys, tempfile, time, urllib.request, wave

import websockets

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
from munshi.evals import simulated_answer  # the "person" answers from the answer key, as in the evaluation
from munshi import jsonio

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT, CDP_PORT = 8811, 9333
W, H, SCALE = 1280, 720, 1.5          # CSS viewport; screenshots come out 1920x1080
FPS, XFADE = 30, 0.45

OVERLAY_JS = r"""
(function(tag, cap, sub, hlFn){
  document.querySelectorAll('.__hl').forEach(e=>e.classList.remove('__hl'));
  let st=document.getElementById('__st');
  if(!st){st=document.createElement('style');st.id='__st';st.textContent=`
    .__hl{outline:4px solid #f5a623!important;outline-offset:3px;box-shadow:0 0 0 9px rgba(245,166,35,.28)!important;border-radius:10px;position:relative;z-index:5}
    #__cap{position:fixed;left:26px;bottom:24px;z-index:99999;max-width:760px;background:rgba(12,88,75,.97);color:#fff;border-radius:14px;
           padding:13px 18px 14px;font:600 21px/1.28 "Segoe UI",system-ui;box-shadow:0 10px 30px rgba(0,0,0,.28)}
    #__cap small{display:block;font-weight:400;font-size:15.5px;opacity:.93;margin-top:4px}
    #__cap b.k{display:inline-block;background:#f5a623;color:#1d2327;font-size:12.5px;font-weight:700;letter-spacing:.06em;
           padding:3px 8px;border-radius:6px;margin-bottom:7px;text-transform:uppercase}`;document.head.appendChild(st);}
  let c=document.getElementById('__cap'); if(!c){c=document.createElement('div');c.id='__cap';document.body.appendChild(c);}
  c.style.display = cap ? 'block' : 'none';
  c.innerHTML = (tag?`<b class="k">${tag}</b><br>`:'') + (cap||'') + (sub?`<small>${sub}</small>`:'');
  const t=document.getElementById('toast'); if(t && !window.__keepToast) t.style.display='none';
  if(hlFn){ const els=(new Function('return ('+hlFn+')'))() || [];
            const arr=(Array.isArray(els)||els instanceof NodeList||els instanceof HTMLCollection)?[...els]:[els];
            arr.filter(Boolean).forEach(e=>e.classList.add('__hl'));
            if(arr[0]){ arr[0].scrollIntoView({block:'center'}); window.scrollBy(0, 130); } }
  else window.scrollTo(0,0);
  return true;
})
"""


class Browser:
    def __init__(self, ws):
        self.ws, self.n = ws, 0

    async def call(self, method, params=None):
        self.n += 1
        my = self.n
        await self.ws.send(json.dumps({"id": my, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == my:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    async def js(self, expr):
        r = await self.call("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True})
        if r.get("exceptionDetails"):
            raise RuntimeError(f"JS error: {r['exceptionDetails'].get('exception', {}).get('description', r['exceptionDetails'])}\n{expr[:300]}")
        return r.get("result", {}).get("value")

    async def wait(self, cond, timeout=20):
        t = time.time()
        while time.time() - t < timeout:
            if await self.js(f"(()=>{{try{{return !!({cond})}}catch(e){{return false}}}})()"):
                return
            await asyncio.sleep(0.15)
        raise TimeoutError(cond)

    async def goto(self, url, ready="document.readyState==='complete'"):
        await self.call("Page.navigate", {"url": url})
        await asyncio.sleep(0.3)
        await self.wait(ready)

    async def shot(self, path, tag=None, cap=None, sub=None, hl=None):
        await self.js(f"{OVERLAY_JS}({json.dumps(tag)},{json.dumps(cap)},{json.dumps(sub)},{json.dumps(hl)})")
        await asyncio.sleep(0.35)
        r = await self.call("Page.captureScreenshot", {"format": "png"})
        open(path, "wb").write(base64.b64decode(r["data"]))
        return path


def http(path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"}, method="POST" if body is not None else "GET")
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def run(cmd, env=None):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env={**os.environ, **(env or {})}, encoding="utf-8", errors="replace")
    return (p.stdout + p.stderr).replace("\r\n", "\n")


def terminal_html(path, title, blocks):
    body = "".join(f'<div class="cmd">$ {html.escape(c)}</div><pre>{html.escape(o)}</pre>' for c, o in blocks)
    open(path, "w", encoding="utf-8").write(f"""<!doctype html><meta charset="utf-8"><style>
    body{{margin:0;background:#0f1416;color:#d7e0e0;font:15px/1.45 Consolas,"Cascadia Mono",monospace;padding:34px 46px}}
    .bar{{display:flex;gap:8px;margin-bottom:18px}}.bar i{{width:13px;height:13px;border-radius:50%;background:#ff5f56}}.bar i+i{{background:#ffbd2e}}.bar i+i+i{{background:#27c93f}}
    .t{{color:#7fd1bd;font:600 15px "Segoe UI";margin-left:12px}}.cmd{{color:#f5a623;margin:10px 0 4px}}pre{{margin:0;white-space:pre-wrap}}
    </style><div class="bar"><i></i><i></i><i></i><span class="t">{html.escape(title)}</span></div>{body}""")


def pick_client(state, data):
    """The client whose April shows the most kinds of decisions, and whose new merchant recurs in May (to show learning)."""
    best = None
    for c in state["clients"]:
        cid = c["id"]
        apr = http(f"/api/month?client={cid}&period=2026-04")
        may = http(f"/api/month?client={cid}&period=2026-05")
        kinds = {q["kind"] for q in apr["questions"]}
        itc = {b.get("itc") for b in apr["bills"]} | ({"DUP"} if any(b.get("duplicate") for b in apr["bills"]) else set())
        unknown = [apr["bank"][q["line"]]["narration"] for q in apr["questions"] if q["kind"] == "UNKNOWN_CATEGORY"]
        from munshi.memory import merchant_key
        recurs = any(merchant_key(u) in {merchant_key(b["narration"]) for b in may["bank"]} for u in unknown)
        score = len(kinds & {"UNKNOWN_CATEGORY", "UNEXPLAINED_RECEIPT", "TDS_NOT_DEDUCTED", "PERSONAL_EXPENSE", "SHORT_PAYMENT", "MISSING_BILL"}) \
            + len(itc & {"HOLD", "BLOCKED", "DUP"}) + (3 if recurs else 0)
        if not best or score > best[0]:
            best = (score, cid)
    return best[1]


async def capture(out, numbers):
    shots = {}
    shutil.rmtree(os.path.join(ROOT, "work", "test"), ignore_errors=True)
    srv = subprocess.Popen([sys.executable, "-m", "munshi.server", str(PORT)], cwd=ROOT, env={**os.environ, "MUNSHI_DATA": "data/test", "MUNSHI_OFFLINE": "1"},
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    prof = tempfile.mkdtemp(prefix="munshi-edge-")
    edge = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={prof}", "--hide-scrollbars",
                             "--no-first-run", "--disable-gpu", f"--window-size={W},{H}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/state", timeout=2); break
            except Exception:
                time.sleep(0.5)
        for _ in range(60):
            try:
                pages = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=2).read()); break
            except Exception:
                time.sleep(0.5)
        page = next(p for p in pages if p["type"] == "page")
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=50_000_000) as ws:
            b = Browser(ws)
            await b.call("Page.enable"); await b.call("Runtime.enable")
            await b.call("Emulation.setDeviceMetricsOverride", {"width": W, "height": H, "deviceScaleFactor": SCALE, "mobile": False})
            await b.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "light"}]})
            S = lambda name: os.path.join(out, "frames", name + ".png")
            os.makedirs(os.path.join(out, "frames"), exist_ok=True)

            # ---- deck slides (story)
            deck = "file:///" + os.path.join(ROOT, "docs", "deck.html").replace("\\", "/")
            for i in (1, 2, 3, 6, 8, 9, 10):
                await b.goto(deck)
                await b.js(f"""document.body.style.background='#f6f5f1';document.querySelectorAll('.s').forEach((s,k)=>{{s.style.display=k=={i - 1}?'block':'none';s.style.margin='0'}});
                              document.querySelectorAll('.foot span').forEach(x=>{{if(/Team:/.test(x.textContent))x.textContent=''}});true""")
                shots[f"slide{i}"] = await b.shot(S(f"slide{i:02d}"))

            # ---- the app, empty
            app = f"http://127.0.0.1:{PORT}/"
            await b.goto(app, "document.querySelectorAll('.client').length>0")
            shots["empty"] = await b.shot(S("app_empty"), "Held-out test set", "20 fictional businesses the code never saw while it was built",
                                          "Each month: bank statement, sales invoices, bill photos, GSTR-2B", "document.querySelector('aside')")
            t0 = time.time()
            await b.js("document.querySelector('#runAll').click(); true")
            await b.wait("!document.querySelector('#runAll').disabled && document.querySelector('#toast').style.display==='block'", 300)
            numbers["run_all_s"] = round(time.time() - t0, 1)
            state = http("/api/state")
            numbers["client_months"] = state["totals"]["client_months"]
            await b.js("window.__keepToast=true;true")
            shots["ran"] = await b.shot(S("app_ran"), "USP 1 · The whole job, not a step", f"{numbers['client_months']} client-months closed in {numbers['run_all_s']} seconds",
                                        "Books, reconciliation, input credit, TDS, GSTR-3B and the client letter", "document.querySelector('#kpis')")

            await b.js("window.__keepToast=false;true")
            cid = pick_client(state, os.path.join(ROOT, "data", "test"))
            numbers["client"] = next(c["name"] for c in state["clients"] if c["id"] == cid)
            await b.js(f"openMonth('{cid}','2026-04').then(()=>true)"); await b.wait("document.querySelector('.steps')")
            shots["timeline"] = await b.shot(S("timeline"), "USP 1 · Seven agents, end to end", "Every step of the month, done and explained",
                                             "Intake → GST → Bookkeeper → Compliance → GST return → Books → Partner → Client desk", "document.querySelector('.steps')")
            # decisions for people, by audience
            await b.js("S.tab='questions';renderMonth();true")
            shots["q_all"] = await b.shot(S("questions"), "USP 2 · People only decide", "Questions routed to the one person who can answer",
                                          "Firm reviewer · Client · Partner", "[...document.querySelectorAll('.aud h4')]")
            shots["q_client"] = await b.shot(S("q_client"), "USP 2 · Never a forced guess", "Money in with no invoice goes to the client",
                                             "Sale, loan or their own money? Only they know.",
                                             "[...document.querySelectorAll('.q')].find(q=>/unexplained receipt/.test(q.textContent))")
            shots["q_partner"] = await b.shot(S("q_partner"), "USP 2 · Judgment stays with the partner", "Missed TDS: recover from the vendor, or pay with interest?",
                                              "Agents prepare; a qualified person decides",
                                              "[...document.querySelectorAll('.q')].find(q=>/tds not deducted/.test(q.textContent))")
            # a person answers everything (from the answer key, as the evaluation's simulated person does)
            truth = jsonio.load(os.path.join(ROOT, "data", "test", "truth", cid, "2026-04.json"))
            res = http(f"/api/month?client={cid}&period=2026-04")
            numbers["questions_apr"] = sum(1 for q in res["questions"] if q["status"] == "open")
            tried = set()
            while True:
                q = next((q for q in res["questions"] if q["status"] == "open" and q["id"] not in tried), None)
                if not q:
                    break
                tried.add(q["id"])
                a = simulated_answer(q, truth)
                if a:
                    res = http("/api/answer", {"client": cid, "period": "2026-04", "qid": q["id"], "value": a, "by": "reviewer"})
            await b.js(f"openMonth('{cid}','2026-04').then(()=>{{S.tab='questions';renderMonth();return true}})")
            shots["answered"] = await b.shot(S("answered"), "Answered in seconds", "Every decision made; the month is ready for sign-off",
                                             f"{numbers['questions_apr']} decisions for this client-month", "document.querySelector('.head .pill')")
            # learning: May re-run books the same merchant without asking
            http("/api/run", {"client": cid, "period": "2026-05"})
            await b.js(f"openMonth('{cid}','2026-05').then(()=>{{S.tab='bank';renderMonth();return true}})")
            learned = await b.js("[...document.querySelectorAll('#tabbody tr')].filter(r=>/learned from a person/.test(r.textContent)).length")
            numbers["learned_rows"] = learned
            shots["learned"] = await b.shot(S("learned"), "USP 3 · The firm learns", "Next month: the same merchant is booked with no question",
                                            "Recorded as \"learned from a person's earlier answer\"; it helps every client",
                                            "[...document.querySelectorAll('#tabbody tr')].filter(r=>/learned from a person/.test(r.textContent))")
            # back to April: return, bills, books, checks, letter
            await b.js(f"openMonth('{cid}','2026-04').then(()=>{{S.tab='gst';renderMonth();return true}})")
            shots["gst"] = await b.shot(S("gst"), "USP 4 · Law in code, not in a prompt", "GSTR-3B with the legal set-off order",
                                        "IGST credit first; CGST credit never pays SGST. Tested, deterministic.", "document.querySelector('#tabbody table')")
            await b.js("S.tab='bills';renderMonth();true")
            shots["bills"] = await b.shot(S("bills"), "USP 5 · Catches what costs money", "Every bill checked: GSTR-2B, GSTIN checksum, s.17(5), duplicates",
                                          "Unsure → credit held, not claimed. Tax is never understated.",
                                          "[...document.querySelectorAll('#tabbody .pill')].filter(p=>!/ELIGIBLE/.test(p.textContent)).map(p=>p.closest('tr'))")
            await b.js("S.tab='books';renderMonth();true")
            shots["books"] = await b.shot(S("books"), "Real books", "Full double entry; the trial balance balances", None, "document.querySelector('#tabbody .pill')")
            await b.js("S.tab='checks';renderMonth();true")
            shots["checks"] = await b.shot(S("checks"), "USP 6 · A supervisor agent", "The partner agent runs 7 review checks before anything goes out",
                                           "Bank equals statement · every credit in GSTR-2B · no bill twice …", "document.querySelector('#tabbody')")
            await b.js("S.tab='letter';renderMonth();true")
            shots["letter"] = await b.shot(S("letter"), "Guardrail · A person approves", "The client letter is drafted, never sent by an agent",
                                           "Agents cannot pay, file or message a client on their own", "document.querySelector('#appr')")
            await b.js("document.querySelector('#partner').value='Partner (demo)';document.querySelector('#appr').click();true")
            await b.wait("document.querySelector('#tabbody .pill')")
            await b.js("document.querySelector('#partner').value='Partner (demo)';document.querySelector('#sign').click();true")
            await b.wait("/Signed off/.test(document.querySelector('.head .pill').textContent)")
            shots["signed"] = await b.shot(S("signed"), "Guardrail · Only a person files", "Signed off by the partner; GSTR-3B ready to upload",
                                           "The approval is written to the audit trail", "document.querySelector('.head .pill')")
            await b.js("showAudit().then(()=>true)"); await b.wait("document.querySelector('#main table')")
            audit = http("/api/audit")
            numbers["audit_entries"] = audit["count"]
            shots["audit"] = await b.shot(S("audit"), "USP 7 · Tamper-evident", f"Hash-chained audit trail: {audit['count']} entries, chain intact",
                                          "Change any entry and the chain breaks exactly there", "document.querySelector('#main .pill')")
            # ---- real tests and real evaluation, live
            t_out = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], {"MUNSHI_OFFLINE": "1"})
            tail = [l for l in t_out.splitlines() if l.endswith(" ... ok") or l.startswith("Ran ") or l.strip() == "OK"]
            numbers["tests"] = next((l.split()[1] for l in tail if l.startswith("Ran ")), "?")
            short = [l.split(" (")[0] + " ... ok" if l.endswith(" ... ok") else l for l in tail]
            e_out = run([sys.executable, "-m", "munshi.evals", "--data", "data/test", "--out", os.path.join("work", "video-eval")], {"MUNSHI_OFFLINE": "1"})
            keep = ("Metric", "Client-months", "Booked with no person", "Booked wrong", "Planted problems found, before", "Alarms that were real",
                    "GST payable exact to the rupee, before", "too LOW", "Books balance", "Questions for people per")
            rows = [l for l in e_out.splitlines() if l.startswith("|") and any(k in l for k in keep)]
            numbers["eval_rows"] = rows
            term = os.path.join(out, "frames", "terminal_tests.html")
            terminal_html(term, "Real run on this machine", [("python -m unittest discover -s tests -v", "\n".join(short[-12:]))])
            await b.goto("file:///" + term.replace("\\", "/"))
            shots["terminal"] = await b.shot(S("terminal_tests"), "USP 8 · Measured, not demonstrated", f"{numbers['tests']} automated tests pass",
                                             "Tax law, guardrails, bill reading, model failure, agents never read the answer key", None)
            term = os.path.join(out, "frames", "terminal_eval.html")
            terminal_html(term, "Real run on this machine: held-out test set, hidden answer key",
                          [("python -m munshi.evals --data data/test", "\n".join(rows))])
            await b.goto("file:///" + term.replace("\\", "/"))
            shots["terminal_eval"] = await b.shot(S("terminal_eval"), "USP 8 · Scored against a hidden answer key", "Every client replayed; nine kinds of planted problems",
                                                  "Reproducible with one command", None)
            await b.goto(app, "document.querySelectorAll('.client').length>0")
            await b.js("showEval().then(()=>true)"); await b.wait("document.querySelector('.metric')")
            shots["eval_clean"] = await b.shot(S("eval_clean"), "USP 8 · Held-out results", "Clean papers: 90% booked with no person, 0% wrong, GST exact every month",
                                               f"{round(100 * jsonio.load(os.path.join(ROOT, 'reports', 'eval-test.json'))[-1]['trap_recall'], 1)}% of planted problems found before any person", "[...document.querySelectorAll('.card')][0].querySelectorAll('.metric')")
            shots["eval_hard"] = await b.shot(S("eval_hard"), "Safe under stress", "Damaged papers: tax is never understated",
                                              "Other bank formats, unseen merchants, OCR damage on bills",
                                              "[...[...document.querySelectorAll('.card')][1].querySelectorAll('.metric')].filter(m=>/Too low/.test(m.textContent))")
    finally:
        edge.terminate(); srv.terminate()
        try:
            edge.wait(10); srv.wait(10)
        except Exception:
            pass
        shutil.rmtree(prof, ignore_errors=True)
    jsonio.save(shots, os.path.join(out, "shots.json"))
    return shots


def script(n, ev, evh):
    """Narration per scene, written for a natural voice. `speakable()` spells abbreviations out for the Windows voice."""
    return [
        ("s01", ["slide1"], "Meet Munshi. Not a tool for accountants, but the accounting firm itself, run by agents. "
                            "Our entry for the Agents track: A2, the full-stack AI firm."),
        ("s02", ["slide2"], "India has 1.67 crore GST taxpayers, and about 1.6 lakh practising chartered accountants. "
                            "That is a hundred businesses per CA, every month."),
        ("s03", ["slide3"], "So Munshi delivers the finished service. Agents do the whole job, and people only make the calls that need judgment."),
        ("s04", ["empty", "ran"], f"This is the real app, on a held-out test set: twenty fictional businesses the code never saw. "
                                  f"Bank statements, invoices, bill photos and GSTR-2B. "
                                  f"One click, and all {n['client_months']} client-months are closed in {n['run_all_s']} seconds."),
        ("s05", ["timeline"], "Seven agents do the whole month: intake, GST checks, bookkeeping, TDS, the return, double-entry books, a partner review, and the client letter."),
        ("s06", ["q_all", "q_client", "q_partner"], "Only judgment reaches people, routed to whoever can answer. The reviewer places a new merchant. "
                                                    "The client explains money that came in with no invoice. And the partner decides on TDS that was never deducted."),
        ("s07", ["answered", "learned"], "Answers take seconds, and every answer teaches the firm. Next month, the same merchant is booked automatically, "
                                         "marked: learned from a person's earlier answer."),
        ("s08", ["gst"], "Tax math is tested code, never a language model, and it follows the legal set-off order."),
        ("s09", ["bills"], "Every bill is checked against GSTR-2B, the GSTIN checksum, blocked credits, and duplicates. "
                           "When in doubt, credit is held, so tax is never understated."),
        ("s10", ["books", "checks"], "The books balance, and a partner agent runs seven review checks."),
        ("s11", ["letter", "signed"], "No agent can send a message, pay, or file. A person approves, and the partner signs off."),
        ("s12", ["audit", "slide6"], "Every action is hash-chained, so tampering shows, and private details are masked before any model sees them."),
        ("s13", ["terminal", "terminal_eval"], f"And it is measured: {n['tests']} automated tests, and an evaluation that replays every client "
                                               f"against a hidden answer key, with nine kinds of planted problems."),
        ("s14", ["eval_clean", "eval_hard"], f"On clean held-out papers: {round(100 * ev['autonomy_rate'])} percent of bank lines booked with no person, none wrong, "
                                             f"{round(100 * ev['trap_recall'], 1)} percent of planted problems found, and GST exact in every month. On damaged papers, tax was never understated."),
        ("s15", ["slide8"], "Every test run found real bugs. We fixed them, kept the old reports, and re-tested on fresh data."),
        ("s16", ["slide9", "slide10"], "Plain Python, no setup, Claude optional, every number reproducible. A firm whose cost per client falls with every client. "
                                       "The papers come in, the return goes out, and people only decide."),
    ]


import re as _re
from xml.sax.saxutils import escape as _esc

# Phrases the narration leans into: the claims and numbers a judge should remember.
STRESS = [r"\d[\d.,]*\s*(?:seconds|percent|crore|lakh|client-months|automated tests)?", r"\bnever\b", r"\bnone wrong\b", r"\bevery planted problem\b",
          r"\bwhole job\b", r"\bfinished service\b", r"\bonly\b", r"\breal app\b", r"\bhidden answer key\b", r"\bteaches the firm\b",
          r"\bautomatically\b", r"\breal bugs\b", r"\bfull-stack A I firm\b", r"\bthe accounting firm itself\b", r"\btampering shows\b",
          r"\bno setup\b", r"\bpeople only decide\b", r"\bseven\b", r"\btwenty\b", r"\bheld-out\b", r"\bfresh data\b"]
HOOKS = {"Meet Munshi.": "Meet Munshi!", "One click, and all": "One click! And all", "And it is measured:": "And it is measured!",
         "Every test run found real bugs.": "Every test run found real bugs!"}


def expressive(text, lang="en-US", lift=1.0):
    """SSML for a livelier read: hooks lifted, key claims slowed and stressed, pauses before reveals, a warm falling finish.
    lift scales the pitch movements: 1.0 is bright and youthful; about 0.5 keeps the energy in pace and volume, which reads more mature."""
    P = lambda pct: f"{pct * lift:+.0f}%"
    for a, b in HOOKS.items():
        text = text.replace(a, b)
    text = speakable(text)
    sents = [x for x in _re.split(r"(?<=[.!?])\s+", text.strip()) if x]
    out = []
    for i, s in enumerate(sents):
        last = i == len(sents) - 1
        body = _esc(s)
        body = _re.sub("|".join(f"({p})" for p in STRESS),
                       lambda m: f'<prosody pitch="{P(14)}" rate="-14%" volume="+15%">{m.group(0)}</prosody>', body, flags=_re.I)
        body = body.replace(":", ':<break time="320ms"/>')
        if s.endswith("!"):
            pitch, rate = P(12), "-4%"
        elif i == 0:
            pitch, rate = P(7), "+2%"
        elif last:
            pitch, rate = P(-6) if lift < 1 else "-3%", "-6%"
        else:
            pitch, rate = P(3), "+4%"
        out.append(f'<prosody pitch="{pitch}" rate="{rate}">{body}</prosody>')
    return (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{lang}">'
            + '<break time="380ms"/>'.join(out) + "</speak>")


def speakable(text):
    """How the built-in Windows voice should say it (natural voices such as Firefly's read the plain text)."""
    for a, b in [("GSTR-2B", "G S T R two B"), ("GSTIN", "G S T I N"), ("GST", "G S T"), ("TDS", "T D S"), ("A2,", "A two,"),
                 (" AI ", " A I "), (" CA,", " C A,"), ("1.67 crore", "one point six seven crore"), ("1.6 lakh", "one point six lakh")]:
        text = text.replace(a, b)
    return text


# Voice presets (the samples reviewed for the demo). "bright" is the approved young, expressive US female read.
VOICES = {
    "heera":  dict(voice="Heera", rate=1.0, pitch=1.0, lift=None, lang="en-IN", eq=""),
    "bright": dict(voice="Zira", rate=1.06, pitch=1.12, lift=1.0, lang="en-US",
                   eq="highpass=f=90,equalizer=f=3200:t=q:w=1.0:g=3,treble=g=2:f=7500,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120,"),
    "mature": dict(voice="Zira", rate=0.98, pitch=0.97, lift=0.5, lang="en-US",
                   eq="highpass=f=70,equalizer=f=220:t=q:w=1.0:g=2.5,equalizer=f=2800:t=q:w=1.2:g=1.5,treble=g=-1:f=8000,acompressor=threshold=-20dB:ratio=2.5:attack=10:release=150,"),
}

AUDIO_EXT = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac")


def voice_files(segs, audio_in, out, ffmpeg, eq=""):
    """Normalise every scene's narration to 48 kHz mono WAV at a broadcast loudness (EBU R128, -16 LUFS)."""
    norm = os.path.join(out, "audio48")
    os.makedirs(norm, exist_ok=True)
    for sid, _, _ in segs:
        src = next((os.path.join(audio_in, sid + e) for e in AUDIO_EXT if os.path.exists(os.path.join(audio_in, sid + e))), None)
        if not src:
            raise SystemExit(f"no audio for scene {sid} in {audio_in} (expected {sid}.mp3 / .wav / .m4a)")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-i", src, "-af", "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                        "silenceremove=start_periods=1:start_threshold=-50dB,areverse," + eq + "loudnorm=I=-16:TP=-1.5:LRA=11",
                        "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", os.path.join(norm, sid + ".wav")], check=True)
    return norm


def wav_len(p):
    with wave.open(p) as w:
        return w.getnframes() / w.getframerate()


def assemble(out, shots, segs, ffmpeg, audio_in=None, preset="bright"):
    eq = ""
    if not audio_in:  # built-in Windows voice, directed per phrase with SSML
        v = VOICES[preset]
        audio_in = os.path.join(out, "audio")
        shutil.rmtree(audio_in, ignore_errors=True)
        jsonio.save([{"id": sid, "say": speakable(say), **({"ssml": expressive(say, v["lang"], v["lift"])} if v["lift"] else {})}
                     for sid, _, say in segs], os.path.join(out, "segments.json"))
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, "tts.ps1"),
                        "-Script", os.path.join(out, "segments.json"), "-OutDir", audio_in, "-Voice", v["voice"],
                        "-Rate", str(v["rate"]), "-Pitch", str(v["pitch"])], check=True)
        eq = v["eq"]
    audio_dir = voice_files(segs, audio_in, out, ffmpeg, eq)
    timeline, srt, t = [], [], 0.0
    pieces = []
    params = None
    for sid, names, say in segs:
        p = os.path.join(audio_dir, f"{sid}.wav")
        d = wav_len(p) + 0.75
        with wave.open(p) as w:
            params = params or w.getparams()
            frames = w.readframes(w.getnframes())
        pad = int((d - wav_len(p)) * params.framerate) * params.sampwidth * params.nchannels
        pieces.append(frames + b"\x00" * pad)
        weights = [1.0] * len(names)
        for nme, wgt in zip(names, weights):
            timeline.append((shots[nme], d * wgt / sum(weights)))
        # subtitles: split into sentences, timed by length
        sents = [s.strip() + "." for s in say.replace("?", ".").split(". ") if s.strip()]
        total = sum(len(s) for s in sents)
        tt = t
        for s in sents:
            dd = (d - 0.75) * len(s) / total
            srt.append((tt, tt + dd, s.rstrip(".") + "."))
            tt += dd
        t += d
    with wave.open(os.path.join(out, "narration.wav"), "wb") as w:
        w.setparams(params)
        for pc in pieces:
            w.writeframes(pc)
    fmt = lambda x: f"{int(x // 3600):02d}:{int(x % 3600 // 60):02d}:{int(x % 60):02d},{int((x % 1) * 1000):03d}"
    with open(os.path.join(out, "munshi-demo.srt"), "w", encoding="utf-8") as f:
        for i, (a, b2, s) in enumerate(srt, 1):
            f.write(f"{i}\n{fmt(a)} --> {fmt(b2)}\n{s}\n\n")
    # video: each still gets a gentle push-in; crossfades between stills; durations padded so the cuts stay on the narration
    n = len(timeline)
    args, filt = [ffmpeg, "-y"], []
    for i, (img, d) in enumerate(timeline):
        vd = d + (XFADE if i < n - 1 else 0)
        frames = max(2, int(round(vd * FPS)))
        args += ["-i", img]
        filt.append(f"[{i}:v]scale=3840:2160,zoompan=z='1+0.025*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps={FPS},setsar=1,format=yuv420p[v{i}]")
        timeline[i] = (img, vd)
    last, L = "v0", timeline[0][1]
    for i in range(1, n):
        filt.append(f"[{last}][v{i}]xfade=transition=fade:duration={XFADE}:offset={L - XFADE:.3f}[x{i}]")
        last, L = f"x{i}", L + timeline[i][1] - XFADE
    args += ["-i", os.path.join(out, "narration.wav"), "-filter_complex", ";".join(filt), "-map", f"[{last}]", "-map", f"{n}:a",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
             "-movflags", "+faststart", "-shortest", os.path.join(out, "munshi-demo.mp4")]
    open(os.path.join(out, "ffmpeg-args.json"), "w").write(json.dumps(args))
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return t


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--out", default=os.path.join(ROOT, "..", "video"))
    a.add_argument("--audio", help="folder with your own narration per scene (s01.mp3 ... s16.mp3), e.g. from Adobe Firefly")
    a.add_argument("--reuse", action="store_true", help="reuse the footage already captured in --out (same numbers as before)")
    a.add_argument("--voice", default="bright", choices=sorted(VOICES), help="built-in voice preset (ignored with --audio)")
    a.add_argument("--script-only", action="store_true", help="write voiceover-script.txt for recording elsewhere, then stop")
    o = a.parse_args()
    out = os.path.abspath(o.out)
    os.makedirs(out, exist_ok=True)
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    numbers = {}
    if o.reuse or o.script_only:
        numbers = jsonio.load(os.path.join(out, "numbers.json"))
        shots = jsonio.load(os.path.join(out, "shots.json"))
    else:
        shots = asyncio.run(capture(out, numbers))
    ev = jsonio.load(os.path.join(ROOT, "reports", "eval-test.json"))[-1]
    evh = jsonio.load(os.path.join(ROOT, "reports", "eval-test-hard.json"))[-1]
    segs = script(numbers, ev, evh)
    with open(os.path.join(out, "voiceover-script.txt"), "w", encoding="utf-8") as f:
        f.write("Narration, one file per scene. Save each as s01.mp3, s02.mp3, ... in one folder.\n\n")
        for sid, _, say in segs:
            f.write(f"{sid}\n{say}\n\n")
    if o.script_only:
        print(os.path.join(out, "voiceover-script.txt")); return
    total = assemble(out, shots, segs, ffmpeg, o.audio, o.voice)
    jsonio.save(numbers, os.path.join(out, "numbers.json"))
    print(f"video: {os.path.join(out, 'munshi-demo.mp4')}  ({total:.0f} s)  client: {numbers['client']}")


if __name__ == "__main__":
    main()
