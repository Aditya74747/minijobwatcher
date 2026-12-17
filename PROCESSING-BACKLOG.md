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

## Status · 17 December 2026, 02:47 Berlin time

The manual check at 01:30 UTC (run 49951104681) cleared REWE (0) and PENNY (0). Lidl had 79 pending links. Studyheads had 4 links waiting; the cloud now reads its site rules correctly through `robots.py`. No site was paused. No `schedule` run had appeared yet after the cron change to `7,27,47 * * * *`.

## How to proceed

1. Check whether scheduled runs are already processing the backlog. Use the existing `check` workflow for live processing. Avoid overlapping runs and repeated manual triggers.
2. Keep new links first, then process pending links through `listings.refresh`. Retain the 16-page limit per original board per check, the minimum ten-second request gap, longer site delays and refusal pauses. Let subsequent checks continue unfinished work.
3. Include qualifying casual work regardless of posting age. Respect closing dates, the verified workplace requirement and the 120-minute limit each way. Keep cloud and local commute settings separate as described in [CLAUDE.md](CLAUDE.md).
4. Preserve deduplication. Add eligible matches immediately and send each new cloud match once through ntfy. Leave failed deliveries eligible for retry. Never clear history or mark unchecked links as seen to reduce the count.
5. Keep real errors in the run summary. If a site refuses access, pause that site and continue with the others. Only interrupt the owner if a decision or action is required.

After a successful check, verify each board's remaining count. Report one concise summary of links processed, new matches and anything still pending. Distinguish a paused or failed source from a verified empty queue.

## Later

Open items from 17 December 2026. Tick or remove each one when done. Keep the request limits, refusal pauses and the rule against anything that could get this PC or GitHub blocked.

### Cloud runs and backlog

- [ ] Check the run history for events named `schedule`. If none appear within a day of the cron change, tell the owner and propose an option. Do not add an external trigger without the owner's approval.
- [ ] Until scheduled runs work, the owner can start **check** by hand (not the default **test**), at least 15 minutes apart. About five checks clear the 79 Lidl links.
- [ ] After the first check on commit 169c1a3 or later, confirm the Bundesagentur alerts arrived. Expect about ten bundled notifications. Confirm Studyheads opened its 4 detail pages and the summary shows no Arbeitsagentur pause. A 403 or 429 from GitHub's runners pauses the API for a day. If it repeats, record it in PLATFORMS.md and keep the source desktop only.
- [ ] Decrypt the state locally with the key in the ignored cache and report the remaining count per board. Never print the key, topic or home data.

### Sources to check

- [ ] **L'Osteria**: see if the softgarden portal has a branch or location filter that works with a plain GET request. If so, read only the Stuttgart, Degerloch, Esslingen and Ludwigsburg branches. Otherwise keep it manual.
- [ ] **KIKO Milano**: confirm the Stuttgart Gerber shop address from an official page before adding the shop's softgarden jobs.
- [ ] **Marché (Wilhelma catering)**: see if there is a plain GET filter for Stuttgart. Never send the form token.
- [ ] **JOIN**: recheck Stuttgarterfeen Catering (NOVA) and ISOPI for Minijob or part-time roles. A JOIN reader (`https://join.com/companies/<slug>`, office list in embedded JSON) is worth adding when one qualifies.
- [ ] **Paper & Tea** (Personio): add it when a Stuttgart office appears.
- [ ] Not yet checked: Maritim (d.vinci), Aramark at MHP Arena, Manufactum Brot & Butter, Studitemps, Rockit, Block House, Vapiano, Starbucks/AmRest, Backwerk, Kamps, Ditsch, Le Crobag, Nordsee and cinemas. Check robots.txt first. Send at most a few requests per host, 15 seconds apart. Never retry after a refusal.
- [ ] Review the Agency filters (`PROFESSIONAL`, `MOBILE`, `OWN_BOARDS` in `agency.py`) against the alerts the owner receives. Relax or tighten them only for odd jobs: café, shop, kitchen, cleaning, helper and event work.
- [ ] Record any site that refuses or blocks persistently in both PLATFORMS.md and Platforms.html.
