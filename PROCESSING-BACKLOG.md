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

- [x] Scheduled runs never fired. The workflow's **next** job chains a check every 20 minutes (17 December 2026).
- [x] Lidl backlog cleared (0 pending at 07:46 UTC). Every board queue was clear at 13:27 UTC.
- [x] The chain stopped after GitHub's single scheduled run at 07:45 UTC. Fixed with the gate job and hourly backstop; confirmed at 13:05 and 13:25 UTC (one manual check, then a chained one 20 minutes later).
- [x] L'Osteria failed in the cloud because two threads saved the shared softgarden pacing file at once. Fixed: softgarden sources run in one group and saves are locked. The unexplained failures at 04:47, 07:07 and 07:27 UTC were most likely this race; each run now stores `last_run` in the encrypted state.
- [x] ALDI SÜD and Kaufland timed out for every GitHub request from 02:07 UTC. The cloud skips them (desktop only).
- [x] Bundesagentur alerts arrived (alerts rose from 142 to 272 on the first check). Studyheads opened its 4 detail pages. No Arbeitsagentur pause.
- [ ] Ongoing: after any failed run, decrypt the state locally and read `last_run` (outcome and source notes). Never print the key, topic or home data.

### Sources to check

- [x] **L'Osteria**: read from its public job feed, one request per check.
- [x] **KIKO Milano**: Das Gerber address confirmed on KIKO's store locator (Sophienstraße 21, 70178). Tracked via softgarden.
- [x] **Marché**: one GET of `/Jobs` per check (`extras.marche`). It picks up Wilhelma jobs once they appear on Marché's own portal; today they are only on HOGAPAGE.
- [x] **JOIN**: reader added for ISOPI and Stuttgarterfeen Catering (`extras.join_page`). Both currently list only full-time or no jobs.
- [x] **NORDSEE**: feed reader added (`extras.nordsee`). Today only Ausbildung posts in the area.
- [x] **Starbucks**: stays manual. All Stuttgart jobs share one city postcode and name no contract type.
- [x] **Maritim**: stays manual. Its rexx platform blocks scraping tools in robots.txt and filters by POST only.
- [x] Rockit, Studitemps and UFA cinemas: no public listing with a fixed Stuttgart workplace.
- [x] New sources 17 December 2026: RSG Group, 60 Seconds to Napoli, Westwing, McPaper, Hans im Glück and Five Guys.
- [x] Added 17 December 2026: Decathlon, Rossmann, apetito catering, Aramark and Gepp's Food.
- [x] Added 17 December 2026 (second round): Württembergische Landesbibliothek, Søstrene Grene and Bauhaus. Müller and Hochschule Esslingen refused (recorded).
- [x] Action added (six newest sales pages per check).
- [x] Last try 17 December 2026: C&A, Hornbach, Edeka Südwest, Expert, Hellweg, INJOY, Fitness First, Holmes Place and SportScheck have no usable list (EDEKA refused with 403, SportScheck timed out). Fitness First could be retried later by finding its job widget's data source.
- [x] Forums and classifieds reviewed 17 December 2026: stuvus added; Kleinanzeigen (terms forbid automation), markt.de (no workplace), Quoka (403 Cloudflare), Reddit (robots disallow), Locanto (no connection), JobTeaser boards (login) and Fitness First (POST only) stay manual with their own alert features noted in PLATFORMS.md.
- [ ] **Paper & Tea** (Personio `paperandtea`): add an office entry when a Stuttgart office appears.
- [ ] Aramark and Block House failed TLS on 17 December 2026. Retry once, at most, after 24 December 2026.
- [ ] Review the Agency filters (`PROFESSIONAL`, `MOBILE`, `OWN_BOARDS` in `agency.py`) when the owner reports a wrong or missing alert. Only for odd jobs: café, shop, kitchen, cleaning, helper and event work.
- [ ] Record any site that refuses or blocks persistently in both PLATFORMS.md and Platforms.html.
