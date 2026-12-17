# Mini Jobwatcher — Claude handoff

Work only in this folder. The sibling `jobwatcher` project belongs to a separate session. Leave its code, Git history, databases, credentials, ntfy topic and automation alone. Check `git status --short --branch` before editing and preserve concurrent work.

Read [AGENTS.md](AGENTS.md) for project rules, [README.md](README.md) for matching and travel estimates, [CLOUD.md](CLOUD.md) for deployment, and [PLATFORMS.md](PLATFORMS.md) for source decisions. Keep this handoff current when behavior or deployment changes.

Read [PROCESSING-BACKLOG.md](PROCESSING-BACKLOG.md) for quiet processing of pending job links. Its **Later** section lists open follow-ups (scheduled runs, sources to check). Work through it and keep it current.

## What the owner wants

Find student-friendly Minijobs, odd jobs, one-day shifts and part-time work around Stuttgart across all sectors. Prefer direct employer sites. Require a verified workplace and an estimated journey of at most 120 minutes **each way**. Show every first qualifying discovery immediately, including older posts and previously pending links. Respect explicit closing dates. Preserve deduplication and avoid repeat alerts.

## Two independent ways to run

- **Desktop** — `Refresh.cmd` checks sites and opens `Stuttgart jobs.html`. It uses the private local starting point, sends no notifications and has no scheduler. Saved, Applied and Hidden are browser-local. Preserve the existing storage key. Dated entries in `local-picks.json` are manual and stay off the cloud alert feed.
- **Cloud** — [GitHub Actions](https://github.com/Aditya74747/minijobwatcher/actions/workflows/watch.yml) runs `cloud.py` from public `main`. The owner chose Stuttgart Hauptbahnhof (A.-Klett-Platz) with 25 extra minutes included in each direction. Keep all home-derived data on the PC. The two result sets may differ. A cloud run does not rebuild the desktop dashboard.
- **Notifications** — `test` sends one real ntfy message. `check` contacts boards, sends new matches and updates encrypted history. Both have side effects. Use offline tests for development. Never mark a failed delivery as sent.

## Last verified snapshot · 17 December 2026, 00:58 Berlin time

- All 17 sources had returned data. No active source was paused. The desktop snapshot had 138 options, including 25 Minijobs and 18 manual links.
- The [first live cloud check](https://github.com/Aditya74747/minijobwatcher/actions/runs/49929901444) succeeded. ntfy received a test and a real Weidemann alert. Cloud detail checks still pending were Lidl 95, REWE 9 and PENNY 1. These are links awaiting verification.
- **Update 17 December 2026, 02:33 Berlin time** — the manual check at 01:30 UTC (run 49951104681, commit 0163d90) succeeded. Cloud queue: REWE 0, PENNY 0, Lidl 79 pending (was 95), Studyheads 4 (blocked by the Python 3.12 robots reading, see below). No site pauses. Still no `schedule` events in the run history after the push; recheck before proposing another scheduler.
- **First follow-up** — check the workflow history for runs whose event is `schedule`. All three runs observed at the snapshot were manual dispatches. The cron was changed on 17 December 2026 at the owner's request to `7,27,47 * * * *` (every 20 minutes). GitHub's scheduler fired once (07:45 UTC); the first chain version then stood aside for it and stopped. Now the **next** job always starts the next check 20 minutes after each check began, and ignores scheduled runs. The cron is an hourly backstop (`50 * * * *`) behind a **gate** job that checks only when no dispatched check started in the last 30 minutes. A manual **check** takes over or restarts the chain. Each run stores its outcome and full source notes in the encrypted state (`last_run`); decrypt locally to diagnose, since job logs need admin login. State reads and saves retry once and never overwrite newer history. The fallback option, which needs the owner's approval and token, is cron-job.org calling the workflow_dispatch API. No external trigger was configured. Check recent runs before proposing another scheduler.

## Source coverage and safe expansion

- `boards.py` and `listings.py` handle Milaneo, REWE, PENNY, Lidl, REWE Group, ALDI SÜD, Kaufland and Studyheads (public sitemap; each advert must state its own work postcode, regional "und Umgebung" pools are excluded). Preserve the 16-detail-page limit per board per check and prioritize new links.
- `extras.py` handles PULS, VELS, Fun Sport Events, Schülerhilfe, FITSEVENELEVEN, inboundBUZZ, THOMAS SABO (Marktplatz shop only), Pepco (Milaneo store only), Jugendherberge BW, ONLY & SONS, ONLY Stores, chicco di caffè, Weidemann, Studierendenwerk Stuttgart and KIKO Milano (Das Gerber, Sophienstraße 21), plus Marché (`marche`, venue coordinates), NORDSEE (`nordsee`, Atom feed, needs a named Standort), ISOPI and Stuttgarterfeen Catering (`join_page`, one-office JOIN companies), Westwing (Personio), McPaper and Hans im Glück (softgarden), 60 Seconds to Napoli (`recruitee`), Five Guys (`teamtailor`), RSG Group (`rsg`, list every 3 h, studio details cached a week), Decathlon (`decathlon`, sitemap slugs with store postcode), apetito catering (`apetito`, map-data.json), Aramark (`aramark`, onlyfy), Action (`action`, six newest sales pages per check via `cached_details`; `listings.posting` uses raw_decode for trailing junk), Søstrene Grene (`sostrene`, newest ten with deadline), Bauhaus (`bauhaus`, sitemap slugs), the WLB library (`parse_page`, student/helper titles only) and Gepp’s Food (`gepps`, Personio HTML board; runs in the Personio group). `extras.cached_details` opens a local job page once a week. Rossmann is a board in `boards.sources` (sitemap index, `/stellenanzeige/` links). L’Osteria from its softgarden `jobs.feed.json` (`SGFEEDS`). `career.softgarden.de` hosts share the softgarden.io pacing lane. Agency results are deduplicated per employer, title and address (`agency.unique`). ALDI SÜD and Kaufland time out for GitHub's servers, so the cloud skips them (`listings.CLOUD_SKIP`, summary label "desktop only"); the PC still checks them. softgarden lists and job pages accept nearby towns (`extras.AREA_TOWNS`, 70xxx–73xxx). The shared `exclude` pattern lets Hausmeister through. `boards.save` holds a lock, as parallel sources share pacing files. A robots.txt that is missing (4xx) or redirects counts as no rules (RFC 9309); refusals still pause the host.
- `agency.py` reads the Bundesagentur Jobbörse API (owner's request 17 December 2026, method taken read-only from the sibling jobwatcher): Minijobs and part-time Aushilfe within 20 km, direct employers only, odd jobs only (`PROFESSIONAL`, `MOBILE`, `OWN_BOARDS` filters). Its host answers robots.txt with 403 (RFC 9309: no rules); never request www.arbeitsagentur.de.
- `robots.py` is CPython 3.14's robots parser (one private call replaced) so the runner's Python 3.12 reads rules like `Disallow: /jobs?` correctly. Use it instead of `urllib.robotparser`.
- The owner's priority: never get this PC's IP or the GitHub runners blocked. Keep the ten-second minimum gap per site, longer required delays, shared Personio and softgarden pacing, and refusal pauses. Never bypass blocks or probe Workday. Keep JOBRUF, the excluded SmartRecruiters search API and restricted commercial portals manual. Distinguish access refusals from missing workplace details. Update both [PLATFORMS.md](PLATFORMS.md) and [Platforms.html](Platforms.html) when coverage changes.
- Reviewed 17 December 2026: Studyheads added. Zenjob (app-only shifts), InStaff (town only), STUDENTpartout (agency office instead of assignment site) stay manual; jobvalley met a browser check (HTTP 429) and is excluded. Check permissions and workplace precision before adding any reader. Python versions differ on robots rules: the runner's Python 3.12 reads Studyheads' `Disallow: /jobs?` as `/jobs`, so the cloud stops Studyheads before detail pages (desktop on 3.14 reads it correctly). Fixed 17 December 2026 by `robots.py`. The cloud run summary labels each source as checked, queue clear, paused after a refusal or error (24 h for 401/403/429, 1 h otherwise), stopped early, desktop only or check failed.

## Privacy and verification

Never print, publish or commit the address, coordinates, walking data, topic, private subscription link, encryption key, `origin.local.json`, `Subscribe.html`, `cache/`, `seen.json`, `vvs.zip` or the generated dashboard. Preserve `watch.enc` on branch `state` and its key. Resetting either can lose alert history. The actual workflow is [watch.yml](.github/workflows/watch.yml).

Run from this folder on the configured PC.

```powershell
python -B -m unittest -v test_tracker test_cloud
```

All 22 tests passed on 17 December 2026 (Python 3.14 locally; the runner uses 3.12). For dashboard changes, `python -B tracker.py --offline` rebuilds the local HTML and updates local seen state without contacting sites. Check the filters and saved choices afterward.
