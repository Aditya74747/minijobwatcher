# Mini Jobwatcher

Keep the project independent. Do all work in this folder. The original jobwatcher project belongs to another active session. Never use its database, configuration, credentials, notifications, Git files or scheduler.

The owner wants casual student-compatible work only around Stuttgart. Use a 120-minute limit in each direction. Keep uncertain locations out. See README.md for the route assumptions and manual sources.

Start with tracker.py. boards.py checks robots and limits requests. listings.py extracts vacancy data. transit.py builds an offline VVS timetable cache. area.py restricts destinations. local-picks.json contains explicitly checked dated manual links. template.html renders the dashboard. The eight board sources in boards.py (including the Studyheads sitemap) and fourteen additional sources in extras.py, plus the Bundesagentur Jobbörse API in agency.py, are listed in PLATFORMS.md and Platforms.html. Keep both guides in sync. Never automate JOBRUF or the excluded SmartRecruiters API. New softgarden roles need a single workplace. Personio and softgarden tenants share pacing per platform.

Refresh.cmd is manual only. The separate cloud workflow runs scheduled checks. Respect any longer site delay and the current ten-second minimum per site. A refusal stops that host. Leave Workday, blocked hosts and major commercial job portals alone. Do not run broad discovery or install a local scheduler. Keep the cache, seen links, dashboard and timetable local. Test changes offline using python -B -m unittest -v test_tracker. Recheck the travel estimates and the site notes in README.md if you change sources.

The local starting point is a private home, with mapped walks to nearby VVS platforms. Keep origin.local.json private. Do not put its coordinates or the home address in the HTML, route links, logs or this file. The job board refresh needs no geocoding calls. The access distances and local walks are tied to this origin and must be recalculated together if it changes.


Update of 17 December 2026. Show every verified role immediately, including the first check and previously pending URLs. No posting-age threshold or general hourly delay. Preserve genuine closing dates, the detail check limits and the refusal pauses. Only displayed listing IDs go into seen.json. The legacy migration reads the previous dashboard, as the earlier state included unverified links. Softgarden query parameters do not affect identity. Separate workplace fragments on a shared job page are intentional. Use the progress callback after atomic cache writes so the dashboard and console can show matches before the last source finishes. Test the offline render and browser filters after changes.

GitHub deployment on 17 December 2026. Only the mini project belongs to Aditya74747/minijobwatcher. The public main branch holds code and the Actions workflow. Never commit secrets, home data, local caches, seen.json, vvs.zip, Subscribe.html or the generated dashboard. The state branch contains authenticated ciphertext only. Never reset it or rotate its key without migrating existing alert history. Retain the current browser storage key when rebuilding the private dashboard. See CLOUD.md for Actions tests and schedules. Run python -B -m unittest -v test_tracker test_cloud on the configured PC before publishing. Never send a test to the other project's topic.

