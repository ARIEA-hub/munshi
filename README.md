# Munshi: an accounting firm run by agents

**Homingo Hackathon, Edition 01 · Track: Agents · Problem statement A2, "The full-stack AI firm"**

Munshi doesn't sell a tool to accountants: it *is* the accounting firm. A small business sends what it already sends its accountant every month: the bank statement, its sales invoices, photos of purchase bills and the GSTR-2B. Seven agents then do the whole job a bookkeeping and GST firm is paid for:

- the books, in double entry
- reconciliation against bank, invoices and bills
- input-credit checks
- TDS checks
- the GSTR-3B draft
- the month's letter to the client

People appear only where judgment is needed. Each such decision is routed to the one person who should make it: the firm's reviewer, the client, or the partner who signs the return.

> *Munshi* (मुंशी) is the traditional Indian clerk who kept a business's accounts.

| | |
|---|---|
| **The bottleneck** | 1.67 crore active GST taxpayers ([GSTN, June 2026](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/jun/doc2026630905501.pdf)) and about 1.6 lakh chartered accountants in practice ([ICAI](https://www.jurishour.in/columns/india-has-around-4-23-lakh-active-ca/)). That's roughly 100 businesses per practising CA, every month. |
| **What Munshi does** | Closes a client's month in **0.02 s**. **90%** of bank lines are booked with no person, **0** of those were booked wrong, and GST payable is **exact to the rupee in 100%** of held-out client-months. |
| **What people do** | **3.1** decisions per client-month. Most are facts only the client knows (*"was this ₹40,000 your own money or a sale?"*); 0.2 go to the firm's reviewer. |
| **Safety** | Agents cannot pay, file or message a client; a person approves each of those. Text is masked before any model call. Every action goes into a hash-chained audit trail. When unsure, Munshi holds credit and **never under-states tax**: 0 of 120 held-out months. |

**Demo video:** https://youtu.be/mI-06dmh0kI · **Deck:** [docs/Munshi-pitch-deck.pdf](docs/Munshi-pitch-deck.pdf)

All data is synthetic: fictional businesses, made-up GSTINs with valid checksums. No real person's data is used anywhere.

---

## Run it (2 minutes, no API key, no installs)

Requires Python 3.10+, standard library only.

```bash
git clone <this repo> && cd munshi
python -m munshi.server            # open http://127.0.0.1:8000
```

In the app:

1. Press **Run every client's month**. Six fictional clients × three months close in a few seconds.
2. Open any month to see:
   - what each agent did
   - the decisions waiting for people
   - the GSTR-3B draft and the trial balance
   - every bank line with *how* it was booked
   - the bills with their input-credit status
   - the drafted client letter
3. Answer the questions. When you place a new merchant, the firm remembers it next month.
4. When every decision is made, **Sign off GSTR-3B** as the partner. The sign-off goes into the audit trail.
5. **Evaluation** shows the held-out results. **Audit trail** verifies the hash chain live.

Other commands:

```bash
python -m unittest discover -s tests -v                    # 26 tests: rules, guardrails, parsing, regressions, end to end
python -m munshi.synth --out data/mine --clients 10 --seed 1 [--hard]   # make your own fictional clients
python -m munshi.evals --data data/test                    # reproduce the numbers below
```

### Demo video (built from the real app)

```bash
python tools/video/make_video.py --out ../video     # Windows: needs Edge, a Windows voice, and imageio-ffmpeg
```

The builder runs the real app on the held-out test set (`MUNSHI_DATA=data/test`) and drives Edge through it with real clicks. A person's answers come from the answer key, as in the evaluation. The builder then runs the real tests and evaluation, narrates each scene with a Windows Indian English voice (Heera), and writes a 1080p MP4 with an `.srt` subtitle file. Nothing on screen is mocked; the narration voice is synthetic. To use another voice (for example Adobe Firefly text-to-speech), run with `--script-only` to get `voiceover-script.txt`, record one file per scene (`s01.mp3` …), then `--reuse --audio <folder>`: the footage is kept and each scene is timed to its narration.

### Optional: Claude

Install the SDK and set your key:

```bash
pip install anthropic
export ANTHROPIC_API_KEY=...
```

With that set, the bookkeeper asks Claude (`claude-opus-5-5`, low effort, structured output) about bank narrations its rules and memory cannot place, and the client desk drafts the letter with Claude. Three safeguards apply:

- Text is masked first: GSTIN, PAN, account numbers, phone numbers, UPI IDs and personal names become tokens.
- Claude's answer must be an account from the chart, with confidence ≥ 0.85. Anything less goes to a person with Claude's suggestion attached.
- Any model error falls back to a person.

Money math is never done by the model. Every published number was produced **offline**, so anyone can reproduce it exactly.

---

## How it works

```
 client papers ──► Intake ──► GST agent ──► Bookkeeper ──► Compliance ──► GST agent ──► Books ──► Partner ──► Client desk
 (bank CSV,        reads,     reads bills,   every bank     TDS s.194C,    GSTR-3B      double    reviews   drafts the
  invoices,        checks     duplicates,    line: match    due dates      draft and    entry,    7 checks, letter
  bill photos,     balances   GSTIN check,   invoice/bill,                 legal        trial     decides
  GSTR-2B)                    2B match,      rules, memory,                set-off      balance   readiness
                              s.17(5)        Claude, or ask
                                     │              │              │                                 │
                                     └──────────────┴──────┬───────┴─────────────────────────────────┘
                                                           ▼
                                   Questions routed by who can answer them
                     Firm reviewer (seconds) · Client (facts only they know) · Partner (judgment, sign-off)
                                                           │ answers
                                                           ▼
                            Firm memory: learns merchant → account, supplier → account,
                            bills already booked, contractor totals for the year
```

| Agent | Does | Never does |
|---|---|---|
| **Intake** (`agents/intake.py`) | Parses the bank CSV and checks the running balance line by line, so a missing row is caught. Reads OCR text of bills with an OCR-misread fixer (`Tota1` becomes `Total`). | Guess a number it cannot read. Unreadable input becomes a question. |
| **GST** (`agents/gst_agent.py`) | Classifies each bill's input credit: eligible only if it's in GSTR-2B with matching amounts, the GSTIN checksum is valid, it isn't blocked by s.17(5), and it isn't a duplicate. Builds the GSTR-3B with the **legal set-off order** (s.49/49A). | Claim credit that might not be allowed. That credit is held, not lost, and the client is told why. |
| **Bookkeeper** (`agents/bookkeeper.py`) | Books every bank line, in this order: exact invoice/bill match, then part payment, then starter rules, then learned memory, then Claude, then a person. | Force a guess. Money received with no invoice always goes to the client. |
| **Compliance** (`agents/compliance.py`) | Tracks TDS s.194C against the year-to-date contractor total and the filing calendar. | Decide how to fix a missed TDS. That goes to the partner. |
| **Books** (`agents/books.py`) | Turns every decision into a balanced double-entry journal and builds the trial balance. | Post an unbalanced entry. It asserts balance. |
| **Partner** (`agents/partner.py`) | Supervisor with 7 checks: trial balance balances, every bank line is booked, bank equals the statement, output tax ties to the 3B, every credit is in 2B, no blocked credit, no bill booked twice. | File. Filing needs a person's sign-off. |
| **Client desk** (`agents/client_desk.py`) | Writes the month's update in plain words, asking only what the client can answer. | Send it. A person approves first. |

**Why most of it isn't an LLM.** Tax math and set-off order are law, so they are deterministic code with tests. LLMs handle language, which is the ambiguity in bank narrations and the client letter. A model that is "usually right" about GST is a liability; a rule plus a question to a person is not.

**Learning.** When a person answers *"NETVISTA FIBRE is internet (6310)"*, the firm stores the rule, and every client benefits from then on, because merchant categories aren't private. Category questions per client-month: 2.95 in month 1 without learning; with learning 0.25 in month 1 and 0.15 by month 3 (held-out clean set).

## Guardrails (`munshi/guardrails.py`)

1. **Action policy.** Agents can only *propose*. `file_return`, `pay_tax`, `pay_vendor`, `send_client_message` and `write_off` raise `PolicyViolation` without `approved_by`. Unknown actions are always refused. Tested.
2. **Masking.** GSTINs, PANs, account numbers, phone numbers, emails, UPI IDs and personal names are tokenised before text leaves for a model, and restored after. Tested round-trip.
3. **Hash-chained audit trail.** Every agent action and every human decision is chained with SHA-256. Editing any entry breaks the chain at that entry. Tested; verified live in the app.
4. **Conservative tax.** Unsure means credit is held, so tax is never understated: 0 under-statements in 120 held-out months.
5. **Confidence bar.** A model answer below 0.85, or any model failure, goes to a person. Tested with a broken and an unsure model.
6. **The answer key is never read by the agents.** A test asserts that no agent module references the truth files.

---

## Evidence: measured, not demonstrated

The generator (`munshi/synth.py`) creates fictional businesses (agencies, traders, boutiques) and plants nine kinds of real-world problems. The right answers go to a hidden `truth/` folder that only the evaluator reads. The planted problems:

- duplicate bills
- supplier missing from GSTR-2B
- invalid GSTIN
- blocked s.17(5) credit
- payments with no bill
- unexplained receipts
- short payments
- personal spending through the business account
- missed TDS

`munshi/evals.py` runs every client's months in order. After each run a simulated person answers the open questions from the answer key, as the real reviewer, client and partner would, so the firm can learn.

- **Development** used seeds 7 and 8.
- **Held-out test sets** use seeds the code never saw while it was being built: 20 clients × 3 months each, clean and **hard**. The hard set adds other banks' statement formats, merchants no rule knows, and OCR damage on bills (dropped lines, misread letters).

### Results (held-out, v4: `reports/eval-test.md`, `reports/eval-test-hard.md`)

| Metric | Clean papers | Hard papers |
|---|---:|---:|
| Client-months / bank lines | 60 / 1,497 | 60 / 1,501 |
| Bank lines booked with **no person** | **90.6%** (81.8% without learning) | **90.1%** (75.6% without learning) |
| ...of those, booked **wrong** (false-auto) | **0.0%** | **0.0%** |
| Planted problems found, before any person | **99.6%** | **93.6%** |
| Planted problems found, after people answered | 99.6% | **100%** |
| Alarms that were real (precision) | 99.6% | 99.6% |
| Bill fields read correctly | 100% | 99.5% |
| GST payable exact to the rupee, **before any person** | **100%** | 58.3% |
| ...months where tax came out **too low** (unsafe) | **0** | **0** |
| GST payable exact to the rupee, after people answered | 100% | 100% |
| Books balance / partner checks pass | 100% / 100% | 100% / 100% |
| Decisions for people per client-month | **3.1** (5.3 without learning) | 3.8 (7.4 without learning) |
| ...for the firm reviewer | 0.2 | 1.5 |
| Time per client-month | 0.01 s | 0.01 s |

### What went wrong, and what we did about it

- **v1 held-out run** (`reports/v1-heldout/`) found a real bug. When a customer with two open invoices paid one short *before* paying the other in full, the matcher paired the short payment with the wrong invoice, and the full payment then looked unexplained. That cost 4.4% precision. We fixed it (exact matches first across the month), left the v1 numbers in the repo, and **re-validated on fresh seeds (44, 45)** rather than re-scoring the set we had already seen (`reports/v2-heldout/`).
- **Hard papers, before people:** GST is exact in 58% of months (v4; 53% in v3). The cause is bills whose description line was lost in the photo: Munshi won't guess what was bought, so it holds the credit and asks the reviewer to key the bill in. The tax is overstated until then, never understated, and after people answer it's 100%.
- **v2 held-out run** (`reports/v2-heldout/`) missed 3 of 31 "payment with no bill" cases. Root cause: the *is this payee a business?* check didn't recognise names ending in "& Co". The first such advance went to the reviewer as a category question, the firm learned "Everest & Co → supplier account", and it then booked later advances silently without asking for the bill. **Learning masked a check.** We fixed both parts: "& Co" is recognised, and a learned rule for a supplier or customer account can never skip the document check.
- **Fixing that surfaced an older bug.** Supplier names were matched as substrings, so "INDUS" (Indus LLP) matched inside "PINNACLE INDUSTRIES", and which name won depended on Python's randomised set order. Results could therefore differ between runs. Matching is now whole-word, longest name first, and a name with a matching bill wins. Results are now identical under different hash seeds.
- **v3, on fresh seeds (46, 47) never seen before:** the clean set has **zero misses of any kind**: every planted problem found, no false alarms, GST exact every month. Each fix has a regression test.

- **v4, fresh seeds (48, 49):** a bill whose description was lost used to stop *every* check on it. Now the duplicate, GSTIN and GSTR-2B checks still run, the category comes from the supplier's earlier bills or its name ("Annapurna **Caterers**"), and only if both fail is the reviewer asked one question. Hard-paper problems found before any person rose from 85.7% to **93.6%**, GST exact before any person from 53% to 58%, still with zero wrong bookings and zero understated months. The client's covering note is now shown to the reviewer and never acted on, tested with a note that asks for unsafe actions. One clean-set miss remains: a customer with two open invoices paid one short by an amount close to both, so the short payment was matched to the wrong one. It is flagged either way, but against the wrong invoice.

### Limits (honest)

- **Synthetic data.** Real bank statements and bill photos are messier. The next step is a pilot with real businesses who consent, with a person checking 100% of the output until the numbers hold.
- **Simplified law.** Monthly GSTR-3B for a regular taxpayer; TDS s.194C only; no GSTR-1 upload, RCM or composition schemes. Values marked `VERIFY` in `rules.py` must be confirmed with a CA every budget.
- **No real OCR.** The bill text is what an OCR engine would return. Tesseract or a vision model would plug in at `intake.read_bills`.
- **No filing.** Munshi prepares the return; a person uploads it on the GST portal.
- **One month at a time for held credit.** Credit held because a supplier had not filed is not yet carried forward and claimed automatically when it appears in a later GSTR-2B. In the test data no bill settles or appears in another month, so this path is untested; it is next on the list.

---

## Company potential

- **Who pays:** India's small GST-registered businesses (traders, agencies, shops), who today pay a local accountant, file late, or both. Late GSTR-3B attracts a late fee per day and 18% interest on late tax.
- **Why it can be cheaper and faster:** one partner and one reviewer handle the judgment for many clients. People time is about 3.1 short decisions per client-month, and the work is done in seconds, not at month-end crunch.
- **Moat:** the firm memory. Every answer anywhere makes every client's next month need fewer people. The audit trail and conservative policy are what make a partner willing to sign.
- **Next:** GSTR-1 and TDS returns, bank feeds through the Account Aggregator framework, WhatsApp intake of bill photos, more Indian languages in the client letter, then insurance claims and payroll on the same agent-firm pattern.

## Repository

```
munshi/
  rules.py         chart of accounts, GSTIN checksum, legal set-off order, TDS, due dates
  synth.py         fictional clients + planted problems + hidden answer key
  agents/          intake, gst_agent, bookkeeper, compliance, books, partner, client_desk
  memory.py        what the firm learns from people's answers
  guardrails.py    action policy, masking, hash-chained audit
  llm.py           optional Claude backend (masked, validated, falls back to a person)
  firm.py          runs a client's month end to end; answers; sign-off
  evals.py         scoring against the answer key
  server.py        web app (standard library only)
static/index.html  the dashboard
tests/             26 unit, regression and end-to-end tests
data/test*         held-out datasets (fictional), reports/ their scores
docs/              pitch deck, demo script, architecture notes
```

## Tools used (as the rules ask)

- **Code and data:** Python 3 standard library; optional [`anthropic`](https://pypi.org/project/anthropic/) Python SDK with Claude (`claude-opus-5-5`).
- **AI coding assistant:** Claude Code. The team reviewed and can explain every part of the code.
- **Data:** synthetic, generated by `munshi/synth.py`. Market figures from GSTN and ICAI as linked above.

MIT licence.
