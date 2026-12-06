# YouTube upload kit

**Uploaded:** https://youtu.be/mI-06dmh0kI (unlisted, English subtitles, chapters in the description)

These files are ready to upload in YouTube Studio: **Create → Upload videos**.

| | File |
|---|---|
| Video (2:57, 1080p) | `docs/media/munshi-demo.mp4` (full quality: build with `python tools/video/make_video.py --voice bright`) |
| Subtitles (English) | `docs/media/munshi-demo.srt`. In Studio, go to **Subtitles → Add language → English → Upload file → With timing**. |
| Thumbnail (1280×720) | `docs/media/youtube-thumbnail.png`. Custom thumbnails need a verified channel; otherwise pick a frame. |
| Visibility | **Unlisted** (anyone with the link can watch; it won't appear in search) |
| Audience | "No, it's not made for kids" |
| Category | Science & Technology |

## Title

Munshi: an accounting firm run by AI agents | Homingo Hackathon Ed. 01 (A2)

## Description

Munshi isn't a tool for accountants: it is the accounting firm, run by agents. A small business sends what it already sends its accountant (bank statement, invoices, bill photos, GSTR-2B), and seven agents close the month:

- double-entry books
- reconciliation
- input-credit checks against GSTR-2B and s.17(5)
- TDS
- a GSTR-3B with the legal set-off order
- a plain-words client letter

People only decide what needs judgment, and the firm learns from every answer.

This demo is the real app running on a held-out test set of fictional businesses the code never saw.

Measured on held-out synthetic data (120 client-months, hidden answer key, nine kinds of planted problems):
• 90% of bank lines booked with no person, 0% booked wrong
• GST exact to the rupee in every clean month
• Tax never understated, even on deliberately damaged papers
• Agents cannot pay, file or message a client; every action is hash-chained

Code: https://github.com/ARIEA-hub/munshi
Deck: https://github.com/ARIEA-hub/munshi/blob/main/docs/Munshi-pitch-deck.pdf

All data is synthetic. The narration voice is synthetic (Windows text-to-speech).

0:00 Munshi: the firm, not the tool
0:12 The bottleneck: 1.67 crore taxpayers, 1.6 lakh CAs
0:33 The real app on a held-out test set
0:51 Seven agents close the month
1:02 People only decide, routed to the right person
1:17 The firm learns from every answer
1:28 Tax law in code: GSTR-3B and bill checks
1:47 Review checks and guardrails
1:59 Tamper-evident audit trail
2:06 Measured against a hidden answer key
2:34 Bugs found and fixed
2:42 Plain Python, reproducible

#HomingoHackDays #AIAgents #GST

## Tags

AI agents, accounting, GST, GSTR-3B, GSTR-2B, bookkeeping, India, hackathon, agentic AI, Claude, Python, TDS, small business
