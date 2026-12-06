# Demo video script (target 2:30, hard stop 3:00)

Record your screen with OBS, the Windows Game Bar (Win+Alt+R) or Loom, with the browser at 1280×720 or larger. Upload to YouTube as **Unlisted**, or to Loom or Google Drive with link sharing on. Judges score "a clear demo video that shows the project working", so show it working and say numbers out loud.

**Before recording** (fresh state, so the demo starts at zero):

```bash
python -m munshi.server
```

Open http://127.0.0.1:8000. If you've clicked around before, stop the server, delete the `work/demo` folder, and start it again.

| Time | Screen | Say (roughly) |
|---|---|---|
| 0:00–0:15 | The empty dashboard | "India has 1.67 crore GST taxpayers and about 1.6 lakh practising CAs. That's a hundred businesses per CA, every month. Munshi doesn't sell a tool to accountants. It *is* the accounting firm, run by agents." |
| 0:15–0:30 | Click **Run every client's month** and wait for the toast | "Six fictional clients, three months each. That's eighteen client-months of bank statements, invoices, bill photos and GSTR-2B, closed in a few seconds." |
| 0:30–0:55 | Open the first client's April. Point at **What the agents did** | "Seven agents. Intake reads the papers and checks the bank balance line by line. The GST agent checks every bill: duplicate, valid GSTIN, in GSTR-2B, blocked credit. The bookkeeper books every bank line. Compliance checks TDS. Books does double entry. The partner agent runs seven review checks. The client desk drafts the letter." |
| 0:55–1:25 | **Decisions for people** tab | "People only get what needs judgment, routed to the right person. The firm reviewer: where does this new merchant go? I'll answer *internet*, and the firm remembers it for every client from now on. The client: forty thousand came in with no invoice, own money or a sale? Only they know. The partner: TDS was due on this contractor and wasn't deducted." Answer them all; click **Noted** on the acknowledgements. |
| 1:25–1:45 | **GSTR-3B** tab, then **Bills** | "The 3B follows the legal set-off order: IGST credit first, and CGST credit never pays SGST. This bill's supplier hasn't filed, so the credit is held, not lost. This catering bill is blocked under 17(5). This one is a duplicate and isn't booked twice." |
| 1:45–2:00 | **Books** tab, then type a partner name and **Sign off GSTR-3B** | "Books balance. Agents can't file, pay or message a client; the policy refuses it. Only now can a person sign off, and that sign-off goes into the audit trail." |
| 2:00–2:25 | **Evaluation** | "We measured it against a hidden answer key, on test sets the code never saw. Ninety percent of bank lines booked with no person, zero of them wrong. On clean papers it found every planted problem and got GST exact to the rupee in every month. On deliberately hard papers it's fifty-three percent before people answer, but tax is never understated: when unsure, it holds credit and asks. Each held-out run found a real bug; we fixed it, kept the old report, and re-tested on fresh data." |
| 2:25–2:40 | **Audit trail** | "Every action is hash-chained, so tampering shows. It runs on the Python standard library, Claude is optional, and every number is reproducible with one command. Munshi: the papers come in, the return goes out, people only decide." |

**Tips**

- Zoom the browser to 110–125% so the text is readable in the video.
- Keep the mouse still while you talk, and move it to what you're describing.
- Don't read the slide deck in the video. The video shows the product working; the deck tells the story.
- If something goes wrong on camera, keep going. A real system running live is worth more than a perfect take.
