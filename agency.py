"""Bundesagentur für Arbeit Jobbörse through its public search API (documented as bundesAPI/jobsuche-api).

Only direct employers: temporary agencies and private recruiters are excluded in the query.
The API host publishes no robots.txt (it answers 403, which RFC 9309 treats as no rules).
The www.arbeitsagentur.de website is never requested. One search page per request, at least
ten seconds apart, and a refusal pauses the host as with every other source.
"""
import json
import re
import time
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode

import polite_http as http
from boards import CACHE, clean, exclude, read, role, save

NAME = "Arbeitsagentur"
API = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v6/jobs"
HEADERS = {"X-API-Key": "jobboerse-jobsuche"}   # the public client id of the Jobbörse web app
SITE = CACHE / "rest.arbeitsagentur.de.json"
SAVED = CACHE / "extra-rest.arbeitsagentur.de.json"
GAP = 10
MAX_PAGES = 8
BASE = {"wo": "Stuttgart", "umkreis": 20, "angebotsart": 1,
        "zeitarbeit": "false", "pav": "false", "size": 100}
# Minijobs of every sector, and part-time jobs that call themselves Aushilfe.
QUERIES = [{"arbeitszeit": "mj"}, {"arbeitszeit": "tz", "was": "Aushilfe"}]
# Employers already read from their own boards, so one job does not alert twice.
OWN_BOARDS = re.compile(r"lidl|rewe|penny|aldi|kaufland|studyheads|thomas sabo|pepco|only stores|bestseller"
                        r"|puls|schülerhilfe|fitseveneleven|inboundbuzz|jugendherberge|weidemann|chicco"
                        r"|studentpartout|milaneo", re.I)
# Roles whose workplace moves or is a client's site the posting does not name.
MOBILE = re.compile(r"fahrer|zusteller|kurier|ausliefer|außendienst|aussendienst|promoter|mobile[rn]? "
                    r"|verteiler|springer", re.I)
# The owner wants odd jobs (café, shop, kitchen, cleaning, helper work), not professional roles.
PROFESSIONAL = re.compile(r"sachbearbeit|dozent|lehrkraft|lehrer|assistenz|sekretär|zahn|ärzt|arzt|therapeut"
                          r"|physio|pflegehelf|pflegekraft|pflegefach|altenpflege|krankenpflege|ambulante pflege|apothek|\bpta\b|\bmfa\b|medizinisch|steuer|buchhalt|bilanz|lohnbuchhalt"
                          r"|ingenieur|entwickler|developer|software|\bit\b|informatik|fachberater|unternehmensberater|consult"
                          r"|jurist|anwalt|rechts|notar|kaufm|kauffrau|bürokraft|büromitarbeit|büroassist|im büro|verwaltung|empfang.*praxis"
                          r"|projekt|controll|personalabteilung|personalwesen|recruit|marketing|redakt|grafik|architekt|techniker"
                          r"|elektrik|mechatron|monteur|fliesen|maler|tischler|schreiner|friseur"
                          r"|kosmetik|masseu|erzieh|sozialpäd|psycholog|dolmetsch|übersetz|fahrlehrer", re.I)
CLEANING_FIRM = re.compile(r"gebäudereinigung|gebaeudereinigung|gebäudeservice|gebäudedienste|facility", re.I)


def fetch(params):
    site = read(SITE, {})
    if site.get("pause", 0) > time.time():
        raise RuntimeError("paused until " + time.strftime("%Y-%m-%d %H:%M", time.localtime(site["pause"])))
    time.sleep(max(0, site.get("last", 0) + GAP - time.time()))
    site["last"] = time.time()
    save(SITE, site)
    try:
        return json.loads(http.get_text(API + "?" + urlencode(params), headers=HEADERS, timeout=22))
    except Exception as exc:
        code = getattr(exc.__cause__, "code", None)
        if code not in (404, 410):
            headers = getattr(exc.__cause__, "headers", {}) or {}
            retry = headers.get("Retry-After", "")
            pause = 86400 if code in (401, 403, 429) else 3600
            if retry.isdigit():
                pause = max(pause, int(retry))
            elif retry:
                try:
                    pause = max(pause, parsedate_to_datetime(retry).timestamp() - time.time())
                except (ValueError, TypeError):
                    pass
            site["pause"] = time.time() + pause
            save(SITE, site)
        raise


def to_job(item):
    """A posting with one named work place in the area, or None."""
    places = item.get("stellenlokationen") or []
    if len(places) != 1:
        return None
    place = places[0]
    addr = place.get("adresse") or {}
    postcode, city = str(addr.get("plz") or ""), clean(addr.get("ort") or "")
    ref = str(item.get("referenznummer") or "")
    title = clean(item.get("stellenangebotsTitel") or "")
    employer = clean(item.get("firma") or "")
    if not (re.fullmatch(r"7\d{4}", postcode) and city and ref and title):
        return None
    if exclude.search(title) or MOBILE.search(title) or PROFESSIONAL.search(title) or OWN_BOARDS.search(employer) or CLEANING_FIRM.search(employer):
        return None
    minijob = bool(item.get("istGeringfuegigeBeschaeftigung"))
    if not minijob and not role.search(title):
        return None
    kind = ("Minijob" if minijob else "Student" if re.search("student", title, re.I)
            else "Aushilfe" if re.search("aushilf", title, re.I) else "Teilzeit")
    street = clean(addr.get("strasse") or "")
    job = dict(source=NAME, employer=employer or NAME, title=title,
               url="https://www.arbeitsagentur.de/jobsuche/jobdetail/" + ref,
               city=city, street=street, postcode=postcode, kind=kind,
               posted=str(item.get("datumErsteVeroeffentlichung") or "")[:10])
    # With a street the coordinates are the geocoded address; without one only the postcode centre.
    if street and place.get("breite") and place.get("laenge"):
        job.update(lat=place["breite"], lon=place["laenge"])
    return job


def search():
    jobs = {}
    for query in QUERIES:
        for page in range(1, MAX_PAGES + 1):
            data = fetch(dict(BASE, **query, page=page))
            items = data.get("ergebnisliste") or data.get("stellenangebote") or []
            for item in items:
                job = to_job(item)
                if job:
                    jobs.setdefault(job["url"], job)
            if len(items) < BASE["size"] or page * BASE["size"] >= int(data.get("maxErgebnisse") or 0):
                break
    return unique(jobs.values())


def unique(jobs):
    """Employers often post one job under several reference numbers. Keep the lowest one, so the
    same copy is chosen on every check and one job alerts once."""
    kept = {}
    for job in sorted(jobs, key=lambda j: j["url"]):
        key = (job["employer"].lower(), job["title"].lower(), job["postcode"], job["street"].lower(),
               job.get("lat"), job.get("lon"))
        kept.setdefault(key, job)
    return list(kept.values())


def refresh_agency(offline=False, notify=None):
    rows = read(SAVED, [])
    status = "saved"
    if not offline:
        try:
            rows = search()
            save(SAVED, rows)
            status = "checked"
        except Exception as exc:
            status = "saved only · " + str(exc)[:90]
    if notify and status == "checked":
        notify(rows)
    return [(NAME, rows, f"{NAME} · {len(rows)} {status}")]
