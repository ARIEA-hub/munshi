# Submission checklist (deadline 6 Dec 2026, 11:59 pm IST)

The hackathon asks for four things. Status:

| Required | Where |
|---|---|
| Public GitHub repo with a README and setup steps | This folder. Push it to a **new public** repo (steps below). |
| Demo video link (required) | Ready: `munshi-demo.mp4` (3:33, 1080p, narrated) and `munshi-demo.srt`, built by `tools/video/make_video.py`. Upload as Unlisted on YouTube and add the .srt as subtitles (or Drive with link sharing on). `docs/demo-script.md` is there if you'd rather record yourself. |
| Pitch deck link (required) | `docs/Munshi-pitch-deck.pdf`. Upload to Google Drive and set it to "Anyone with the link". Fill in the team name and repo URL on slides 1 and 10 first (`docs/deck.html`, then re-export, or edit the PDF). |
| Deployed link (optional) | Skip, or run it locally in the video. The app needs no server setup. |

## Push to GitHub

1. On github.com: **New repository** → name it `munshi` → **Public** → don't add a README (this folder already has one).
2. In a terminal inside this folder:

```bash
git remote add origin https://github.com/<your-username>/munshi.git
git push -u origin main
```

## Submit on the dashboard

The team captain submits:

- Repo URL
- Video URL
- Deck URL
- Track: **Agents**
- Problem statement: **A2, The full-stack AI firm**

You can edit it until the deadline.

## Before you submit

- [ ] Repo is **public**, and opens in a private/incognito window
- [ ] Video link plays in a private window
- [ ] Deck link opens in a private window
- [ ] Team name and repo URL filled in on the deck
- [ ] You can explain each agent, the set-off order and the evaluation in your own words (the rules require it)
- [ ] After submitting: LinkedIn post tagging Homingo with #HomingoHackDays (they asked for it in their 3 Dec announcement)

## Short description (paste into the form)

> Munshi is an accounting firm run by agents (A2). A small business sends what it already sends its accountant: bank statement, invoices, bill photos, GSTR-2B. Seven agents close the month end to end: double-entry books, reconciliation, input-credit checks against GSTR-2B and s.17(5), TDS, a GSTR-3B with the legal set-off order, and the client letter. People only decide what needs judgment, routed to the firm reviewer, the client or the partner, and the firm learns from every answer. Agents can't pay, file or message a client without a person; text is masked before any model call, and every action is hash-chained. On held-out synthetic test sets (120 client-months): 90% of bank lines booked with no person and 0% booked wrong; on clean papers 99.6% of planted problems found and GST exact to the rupee in every month; tax never understated. Python standard library, Claude optional, fully reproducible.
