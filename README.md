# Mini Jobwatcher for Stuttgart

[GitHub Actions](https://github.com/Aditya74747/minijobwatcher/actions/workflows/watch.yml) checks 45 local job sources every 20 minutes and sends newly verified opportunities to a separate ntfy topic. [Setup, testing and cron instructions](CLOUD.md).

On the configured PC, open **Stuttgart jobs.html** for local work. Open [Platforms.html](Platforms.html) to explore other sources by hand. [PLATFORMS.md](PLATFORMS.md) records the manual, excluded and tracked sources together.

## Finding new work

Double-click **Refresh.cmd** for a manual check. It opens the dashboard at the end. New matches are printed in the window and written to the dashboard while other sources are still checking. Reload an already open tab to see changes. The desktop dashboard has no scheduled task and sends no alerts of its own. This folder is independent of the other project.

**Newly found** means the first time a result qualifies for the dashboard. This includes first checks, older job posts and jobs that had to wait for a workplace check. Results are sorted by this flag, then the longer estimated journey. An offline rebuild retains new badges. A subsequent live check clears the badges for previously shown results. The search, source, work category and contract filters work together. Saved, applied and hidden choices stay in this browser.

As of 17 December 2026 the dashboard has 138 options, including 25 marked Minijob and 18 links selected manually. One job notice may list several workplaces. This count treats the same work at different branches as separate options. Some roles offer a choice of contracts. Check qualifications, shift times, fees and working hours with the employer. Tutoring on Honorarbasis is fee-based.

## Coverage and limits

- Each refresh checks 45 employer, centre and staffing sources. The eight boards are Milaneo, REWE, PENNY, Lidl, REWE Group, ALDI SÜD, Kaufland and Studyheads. ALDI uses the first Stuttgart page and Kaufland the first two. Studyheads, a student staffing agency, is read from its public sitemap. Only adverts naming a town in the area are opened and each must state its own work postcode. Regional pool adverts ("und Umgebung") are skipped.
- The fourteen additional sources use public employer pages, Personio feeds and softgarden. PULS and Schülerhilfe cover several named locations. VELS and Fun Sport Events read specific public shift notices. Four Personio feeds require an exact local office. THOMAS SABO is limited to its Marktplatz shop and Pepco to its Milaneo store. L’Osteria is read from its softgarden job feed, one request with every job’s address. NORDSEE (Atom feed with a named Standort), ISOPI and Stuttgarterfeen Catering (JOIN pages with one office) and Marché (venue coordinates) cost one request each per check. KIKO’s Das Gerber shop uses its address from KIKO’s store locator. 60 Seconds to Napoli (Recruitee API), Five Guys (Teamtailor feed) and Westwing (Personio) cost one request each. RSG Group (McFIT, JOHN REED) reads its large job list at most every three hours. Decathlon’s sitemap and apetito’s data file cost one request each; The stuvus student union page (paid campus jobs, Vaihingen; postcode 70569 is now placed via the Universität stop) costs one request. Private odd jobs on Kleinanzeigen and other classifieds are not read automatically; PLATFORMS.md explains their own alert features. Alerts never contact anyone: you reply yourself. Action opens its six newest sales job pages per check; Rossmann, Aramark and Gepp’s Food open a local job’s own page once a week for its address. Bauhaus (sitemap), Søstrene Grene (ten newest vacancies, with closing dates) and the Württembergische Landesbibliothek (student and helper postings only) cost one request each. softgarden sources accept nearby towns such as Sindelfingen and Leonberg when the job’s own page gives a 70xxx–73xxx address. Six softgarden lists use a single Stuttgart location and require a confirmed branch or a suitable work address. The reader can check up to three additional local detail pages per employer when needed.
- The Bundesagentur für Arbeit Jobbörse is read through its public search API (`agency.py`): Minijobs, part-time Aushilfe roles and part-time service, kitchen, cleaning, stock, till and sales jobs within 20 km from direct employers, without temp agencies or private recruiters. Only odd jobs count (café, shop, kitchen, cleaning, helper and event work); professional roles, roles without a fixed workplace and employers with their own tracked board are left out. Coordinates are used only when the posting names a street.
- Site rules are read with a copy of Python 3.14's robots parser (`robots.py`), so the GitHub runner's Python 3.12 and the PC give the same answer.
- Up to 16 matching detail pages per board are read in a check. Newly added links take priority over the remaining queue. Existing detail pages can be cached for seven days. This protects the sites and does not set an age cutoff for jobs. At the cloud snapshot, 95 Lidl, 9 REWE and 1 PENNY links were pending. Later checks continue the queue. Every check respects the request gap, site rules and refusal pauses.
- Manual links have a review date. They remain until removed or an explicit deadline passes. They can close between checks. Use the source link to confirm availability. Links in the platform guide open external sites and their results are outside the commute filter.
- No source can guarantee full coverage. The tracker requires a local workplace and both trips within the limit. The site status section shows pending checks and saved results after a source failure.

## Local commute assumptions

The point of departure is your home. The private file `origin.local.json` stores the mapped origin and walking distances to local platforms and nearby workplaces. Keep this file on this PC. The dashboard contains no origin coordinates. Route links send the destination to Google Maps and leave the starting point unset. The connection scan uses the next five weekdays that are not public holidays in Baden-Württemberg, departing at 08:00 and returning by 20:00. Each direction must fit within 120 minutes on every sampled day. The calculation uses GTFS trips, dated service exceptions and explicit transfers with a minimum connection time of three minutes. It excludes destinations with insufficient timetable coverage. Direct walks use mapped distances.

- **Walk** uses nearby pedestrian routes. **Coordinates** uses employer coordinates for the last leg from transit, with a 50% detour allowance. Estimated walking speed is 4 km/h with three extra minutes per walk. Street crossings, barriers and live disruptions are not modelled.
- **Branch area** and **Postcode** use a local reference stop plus the allowance shown on the card. This is a regional estimate. Use **Mapped locations only** to exclude both kinds of approximate location.
- Different shifts can give different times. Check early mornings, weekends, late shifts and the actual store address before applying.

Local footpaths and building location derived from [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL using the [Stuttgart extract from BBBike](https://download.bbbike.org/osm/bbbike/Stuttgart/) dated 12 December 2026. The routes approximate entrances and crossings. The refresh uses the saved walking distances offline.

Timetable data from [VVS via MobiData BW](https://mobidata-bw.de/de/dataset/soll-fahrplandaten-vvs), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The local program filters routes, dates and stops and calculates travel estimates. The downloaded timetable covers 16 December 2026 to 18 March 2027. When a five-day check falls outside its dates, replace vvs.zip with the [latest official timetable](https://download.vvs.de/gtfs_realtime.zip). The next run rebuilds the local route cache.

## Local commands

Run these only inside the mini jobwatcher folder.

```powershell
python -B tracker.py --offline
python -B -m unittest -v test_tracker
```

The offline command rebuilds the dashboard from saved data. It does not update job availability.


