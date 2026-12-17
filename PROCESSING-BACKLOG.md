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

- [x] Scheduled runs never fired. The workflow's **next** job now chains a check every 20 minutes (17 December 2026). One manual **check** starts the chain.
- [x] Lidl backlog cleared (0 pending at 07:46 UTC, 17 December 2026). The chain ran every 20 minutes from 02:06 to 07:27 UTC.
- [ ] The chain stopped after GitHub's single scheduled run at 07:45 UTC; fixed with the gate job and hourly backstop. Confirm it runs every 20 minutes again after one manual **check**.
- [x] L'Osteria failed in the cloud because two threads saved the shared softgarden pacing file at once; fixed (softgarden sources run in one group, saves are locked).
- [x] ALDI SÜD and Kaufland timed out for every GitHub request from 02:07 UTC; the cloud now skips them (desktop only).
- [ ] Checks at 04:47, 07:07 and 07:27 UTC failed after about 70 s without saving state; the cause is not visible without admin logs. Read `last_run` in the decrypted state after the next failure and fix the cause.
- [ ] After the first check on commit 169c1a3 or later, confirm the Bundesagentur alerts arrived. Expect about ten bundled notifications. Confirm Studyheads opened its 4 detail pages and the summary shows no Arbeitsagentur pause. A 403 or 429 from GitHub's runners pauses the API for a day. If it repeats, record it in PLATFORMS.md and keep the source desktop only.
- [ ] Decrypt the state locally with the key in the ignored cache and report the remaining count per board and `last_run`. Never print the key, topic or home data.

### Sources to check

- [x] **L'Osteria**: read from its public job feed, one request per check (17 December 2026).
- [ ] **KIKO Milano**: confirm the Stuttgart Gerber shop address from an official page before adding the shop's softgarden jobs.
- [ ] **Marché (Wilhelma catering)**: `GET https://jobs.marche-international.com/Jobs` returns every job (embedded JSON with Location and GeoLocation); detail pages lack an address. Add a reader when a Stuttgart or Wilhelma job appears there. Never send the form token.
- [ ] **JOIN**: recheck Stuttgarterfeen Catering (NOVA) and ISOPI for Minijob or part-time roles. A JOIN reader (`https://join.com/companies/<slug>`, office list in embedded JSON) is worth adding when one qualifies.
- [ ] **Paper & Tea** (Personio): add it when a Stuttgart office appears.
- [ ] **Starbucks (AmRest)**: SuccessFactors search `https://careers.amrest.eu/starbucks/search/?q=&locationsearch=Stuttgart` (robots allow /search/ and /job/, not /services/). Barista jobs at 70173 name no contract type. Add a reader if postings start naming Minijob or Teilzeit, or if the owner accepts unstated hours.
- [ ] **NORDSEE**: rexx Atom feed `https://karriere.nordsee.com/de/rss_generator-rss0.php?unit=nordsee&lang=de` (town only, "in <town> mit NN Std/Woche"). Add it when a Stuttgart-area Aushilfe or Verkauf job appears and its detail page gives a postcode.
- [ ] **Maritim Hotel Stuttgart** (Seidenstraße 34): look for job pages in the `karriere.maritim.de` pages sitemap.
- [ ] Not yet checked: Rockit, Studitemps (agency with changing sites), UFA cinemas. Aramark and Block House failed TLS on 17 December 2026; retry once at most after a week.
- [ ] Review the Agency filters (`PROFESSIONAL`, `MOBILE`, `OWN_BOARDS` in `agency.py`) against the alerts the owner receives. Relax or tighten them only for odd jobs: café, shop, kitchen, cleaning, helper and event work.
- [ ] Record any site that refuses or blocks persistently in both PLATFORMS.md and Platforms.html.
