"""Local, manual Stuttgart job tracker. No background processes or outbound notifications."""
import argparse
import json
import re
import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime
from html import escape
from urllib.parse import urlsplit, urlencode
from boards import ROOT, CACHE, read, save, sources, saved_links
from extras import extra_rows
from listings import batch
from transit import timetable, LIMIT
from area import estimate

STATE=ROOT/'seen.json'
OUTPUT=ROOT/'Stuttgart jobs.html'

def digest(url):
    if (urlsplit(url).hostname or "").endswith(".softgarden.io"):
        url=url.split("?")[0]
    return hashlib.sha256(url.encode()).hexdigest()[:24]

def baseline(previous, visible):
    # A posting becomes known only when a verified commute allows it onto the page.
    delivered={digest(j["url"]) for j in visible}
    fresh=delivered-previous
    previous.update(delivered)
    return fresh

def shown_ids(state):
    if "shown" in state:
        return set(state["shown"])
    # Old versions counted unread links. Migrate only what the user actually saw.
    if OUTPUT.exists():
        old=OUTPUT.read_text(encoding="utf-8-sig")
        m=re.search(r'<script id="data" type="application/json">(.*?)</script>',old,re.S)
        if m:
            return {j["id"] for j in json.loads(m[1])}
    return set()

def sector(j):
    if j["source"]=="PULS":
        return "Sports & events"
    title=j["title"].lower()
    for pattern,group in [
        ("tierbetreuung|kinderbetreuung|babysitt|hundesitter","Child & pet care"),
        ("nachhilfe|tutor|lehr","Tutoring"),
        ("reinigung|raumpflege|haushalt|housekeeping","Cleaning"),
        ("küche|line cook|restaurant|gast[ro]|barista|servicekraft|bar[mt]|crusty|f&b|catering|spüler","Food & service"),
        ("rezeption|empfang|front office|hotel","Hotels & reception"),
        ("routenbau|lasertag|fitness|sauna|maskottchen|publikumsservice|veranstaltung|event","Sports & events"),
        ("umzug|lager|aufbau|warenverr|kommission|logistik|liefer|sortier|zustell","Stock & logistics"),
        ("social media|marketing|büro|office","Office & media"),
        ("verkauf|kass|modeberatung|verkäufer|markt|sales|shop|einzelhandel","Retail")]:
        if re.search(pattern,title):
            return group
    return "Other"

def local_rows(offline,notify=None):
    candidates=[]
    notes=[]
    if offline:
        results=None
        extra=extra_rows(True)
    else:
        with ThreadPoolExecutor(max_workers=1) as pool:
            extra_task=pool.submit(extra_rows,False,notify)
            results=batch(notify)
            extra=extra_task.result()
    for i,(name,src) in enumerate(sources.items()):
        rows=saved_links(name,src)
        active={r["url"] for r in rows}
        cached=read(CACHE/("jobs-"+urlsplit(src).hostname+".json"),{})
        jobs=rows if name=="Milaneo" else [v["job"] for k,v in cached.items() if k in active and v["job"]]
        pending=len(active-set(cached)) if name!="Milaneo" else 0
        note=f"{name} · {len(jobs)} saved candidates · {pending} pending"
        if results:
            note=results[i][1]
            if "unavailable" in note:
                # Keep the saved queue visible while the board is paused or failing.
                note+=f" · using saved results · {pending} pending"
        candidates.extend(jobs)
        notes.append(note)
    for name,items,note in extra:
        candidates.extend(items)
        notes.append(note)
    candidates.extend(read(ROOT/"local-picks.json",[]))
    return candidates,notes

def selected(candidates,table):
    visible={}
    for j in candidates:
        if not j["url"].startswith("https://") or digest(j["url"]) in visible:
            continue
        if j.get("expires") and j["expires"]<date.today().isoformat():
            continue
        route=estimate(j,table)
        if not route or max(route["out"],route["back"])>LIMIT:
            continue
        # Skip jobs with supervisory responsibilities.
        if any(s in j["title"].lower() for s in ["vertretungsfunktion","verantwortung für ein team","führungskraft"]):
            continue
        visible[digest(j['url'])]=dict(j,route=route,sector=sector(j))
    return sorted(visible.values(),key=lambda j:(j["route"]["minutes"],j["kind"]!="Minijob",j["source"]))

def render(jobs,notes,table,fresh):
    template=(ROOT/"template.html").read_text(encoding="utf-8-sig")
    # Preserve the existing browser status key when updating a private dashboard.
    key="mini.applications.v1"
    if OUTPUT.exists():
        old=re.search(r"const store='([a-z0-9.]{1,60})'",OUTPUT.read_text(encoding="utf-8-sig"))
        if old:
            key=old[1]
    template=template.replace("{{STORE}}",key)
    payload=[]
    for job in jobs:
        j=dict(job)
        j["id"]=digest(j['url'])
        j['new']=j['id'] in fresh
        where=', '.join(filter(None,[j.get('street'),j["postcode"]+" "+j["city"]]))
        j['where']=where
        j['map']="https://www.google.com/maps/dir/?"+urlencode({
            "api":"1",
            "destination":where+", Germany","travelmode":"walking" if j["route"]["accuracy"]=="Walk" else "transit"})
        payload.append(j)
    value=json.dumps(payload,ensure_ascii=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    days=", ".join(date.fromisoformat(d).strftime("%d %b") for d in table["days"])
    return (template.replace("{{RUN}}",datetime.now().strftime("%d %b %Y · %H:%M"))
            .replace("{{DAYS}}",days).replace("{{ORIGIN}}",escape(table["origin"][2]))
            .replace("{{NOTES}}","".join("<li>"+escape(m)+"</li>" for m in notes))
            .replace("{{FEED}}",escape(table["version"])).replace("{{JOBS}}",value))

def write_snapshot(jobs,notes,table,known,fresh):
    fresh.intersection_update(digest(j["url"]) for j in jobs)
    jobs.sort(key=lambda j:digest(j["url"]) not in fresh)
    tmp=OUTPUT.with_suffix('.tmp')
    tmp.write_text(render(jobs,notes,table,fresh),encoding="utf-8")
    tmp.replace(OUTPUT)
    save(STATE,{"shown":sorted(known),"recent":sorted(fresh)})

def run(offline=False):
    table=timetable()
    state=read(STATE,{})
    known=shown_ids(state)
    fresh=set(state.get("recent",[])) if offline else set()
    lock=threading.Lock()

    def notify(items):
        # Publish verified matches while unrelated boards are still checking.
        with lock:
            unseen=[j for j in items if digest(j["url"]) not in known]
            if not unseen or not selected(unseen,table):
                return
            saved,notes=local_rows(True)
            jobs=selected(saved,table)
            found=baseline(known,jobs)
            if not found:
                return
            fresh.update(found)
            write_snapshot(jobs,["Check in progress"]+notes,table,known,fresh)
            for j in jobs:
                if digest(j["url"]) in found:
                    print("NEW",j["source"],"·",j["title"],"·",j["postcode"],j["city"],j["url"],flush=True)

    candidates,notes=local_rows(offline,notify)
    for note in notes:
        print(note,flush=True)
    jobs=selected(candidates,table)
    if not jobs:
        raise RuntimeError("No verified local jobs. Keeping the previous snapshot.")
    fresh.update(baseline(known,jobs))
    write_snapshot(jobs,notes,table,known,fresh)
    print(len(jobs),"listings |",sum(j['kind']=="Minijob" for j in jobs),"Minijobs |",len(fresh),"newly found")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--offline",action="store_true",help="Rebuild without any requests")
    args=parser.parse_args()
    import msvcrt
    with (CACHE/'run.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            raise SystemExit("A refresh is already running.")
        run(args.offline)


