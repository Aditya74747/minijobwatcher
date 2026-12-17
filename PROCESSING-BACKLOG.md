# Claude task — Process the Mini Jobwatcher backlog

Process pending job links and add every verified match through the existing Mini Jobwatcher workflow. Proceed without routine warnings, confirmation prompts or per-batch messages. A nonzero pending count is normal progress. Keep ordinary new-job alerts enabled.

## Starting point

The cloud queue recorded on 17 December 2026 at 00:58 Berlin time contained 105 unchecked links.

| Board | Pending links |
|---|---:|
| Lidl | 95 |
| REWE | 9 |
| PENNY | 1 |

Read the latest **watch** job summary in [GitHub Actions](https://github.com/Aditya74747/minijobwatcher/actions/workflows/watch.yml) before starting. Use current counts. The desktop queue is separate. A notification test does not process links.

## How to proceed

1. Check whether scheduled runs are already processing the backlog. Use the existing `check` workflow for live processing. Avoid overlapping runs and repeated manual triggers.
2. Keep new links first, then process pending links through `listings.refresh`. Retain the 16-page limit per original board per check, the minimum ten-second request gap, longer site delays and refusal pauses. Let subsequent checks continue unfinished work.
3. Include qualifying casual work regardless of posting age. Respect closing dates, the verified workplace requirement and the 120-minute limit each way. Keep cloud and local commute settings separate as described in [CLAUDE.md](CLAUDE.md).
4. Preserve deduplication. Add eligible matches immediately and send each new cloud match once through ntfy. Leave failed deliveries eligible for retry. Never clear history or mark unchecked links as seen to reduce the count.
5. Keep real errors in the run summary. If a site refuses access, pause that site and continue with the others. Only interrupt the owner if a decision or action is required.

After a successful check, verify each board's remaining count. Report one concise summary of links processed, new matches and anything still pending. Distinguish a paused or failed source from a verified empty queue.
