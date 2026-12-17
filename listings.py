"""Bounded, persistent refresh of posted vacancies. No applications or login pages."""
import json
import os
import re
import time
from datetime import date
from urllib.parse import unquote, urlsplit
from concurrent.futures import ThreadPoolExecutor
from boards import CACHE, clean, role, exclude, sources, get, read, save, discover, saved_links
from html import unescape

def match(pattern, body):
    m=re.search(pattern,body,re.I|re.S)
    return clean(m[1]) if m else ""

def posting(body):
    for raw in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>',body,re.I|re.S):
        try:
            # raw_decode tolerates trailing junk after the object (Action's pages).
            data=json.JSONDecoder().raw_decode(raw.strip())[0]
        except ValueError:
            continue
        for part in (data if isinstance(data,list) else [data]):
            if isinstance(part,dict) and part.get("@type")=="JobPosting":
                return part
    return {}

def parse(row,body):
    url=row['url']
    source=row["source"]
    item=posting(body)
    job=item.get("jobLocation",{})
    if isinstance(job,list):
        if len(job)!=1:
            return None
        job=job[0]
    geo=job.get("geo") or {}
    addr=job.get("address") or {}
    place=addr.get("addressLocality","")
    pc=addr.get("postalCode","")
    street=addr.get("streetAddress","")
    title=clean(item.get("title","")) or match(r"<title[^>]*>(.*?)</title>",body)
    title=re.split(r"\s+Stellendetails\s*|\s+\|\s+",title)[0]
    expiry=item.get("validThrough","")[:10] if item.get("validThrough") else ""
    if expiry and expiry<date.today().isoformat():
        return None
    desc=clean(item.get("description",""))
    if source=='ALDI SÜD':
        street=match(r'class="aldi_einsatzort_strasse"[^>]*>([^<]+)',body)
        desc=clean(re.sub(r"<(?:script|style)\b.*?</(?:script|style)>"," ",body,flags=re.S|re.I))
    if source in ("Kaufland","ALDI SÜD"):
        pc=match(r"-(70\d{3})/\d+/?$",url)
        if not pc or not re.search(r"/job/Stuttgart-",url,re.I) or not re.search("jetzt bewerben|apply now",body,re.I):
            return None
        place="Stuttgart"
    if not pc:
        pc=match(r"\b(7\d{4})\b",place) or match(r"-(7\d{4})-",url)
    if source in ("REWE","PENNY"):
        place=place or match(r"Ort:\s*(?:\d{5}\s*)?([^|]{1,50})",desc)
        pc=pc or match(r"Ort:\s*(\d{5})",desc)
        if not role.search(title):
            if "PART_TIME" not in str(item.get("employmentType")) and not re.search(r"(?:Vertragsart|Anstellung):[^|]{0,40}Teilzeit",desc,re.I):
                return None
            title=title+" · Teilzeit"
    if not title or not role.search(title) or exclude.search(title):
        return None
    if "warenverr" in title.lower() and not re.search("minijob|geringf|teilzeit|woche|stunden",title+" "+desc,re.I):
        return None
    place=re.sub(r"^\d{5}\s*","",place).split(",")[0].strip()  # some sites put the street after the town
    if not place:
        return None
    hours=match(r"((?:\d{1,2}\s*(?:bis|[-–])\s*)?\d{1,2}\s*(?:Stunden|Std\.?)\s*(?:/|die |pro |in der )?\s*Woche)",title+" "+desc)
    kind="Minijob" if re.search("mini.?job|geringfügig",title,re.I) else "Student" if re.search("student",title,re.I) else "Aushilfe" if re.search("aushilf",title,re.I) else "Teilzeit" if re.search("teilzeit",title+" "+desc,re.I) else "Warenverräumung"
    return dict(row, title=title, city=place, street=clean(street), postcode=str(pc),
                lat=geo.get("latitude"), lon=geo.get("longitude"),posted=str(item.get('datePosted') or '')[:10],
                expires=expiry, hours=hours,kind=kind,
                employer=(item.get("hiringOrganization") or {}).get("name") or source)

def order(r):
    u=unquote(r['url']).lower()
    group=0 if "minijob" in u else 1 if "aushilf" in u else 2 if "student" in u else 3 if "warenverr" in u else 4
    if group>=2:
        group=2 if "stuttgart" in u and ("warenverr" in u or "reinigung" in u) else group+1
    return group,"stuttgart" not in u

# These SuccessFactors sites never answered GitHub's servers (timeouts from 17 December 2026, 02:07
# UTC) while the PC reaches them. Repeated timeouts can look like abuse, so only the PC checks them.
CLOUD_SKIP={"ALDI SÜD","Kaufland"}

def refresh(name,limit=16,notify=None):
    if name in CLOUD_SKIP and os.environ.get("GITHUB_ACTIONS")=="true":
        return [],f"{name} | desktop only"
    cache=CACHE/("jobs-"+urlsplit(sources[name]).hostname+".json")
    by_url=read(cache,{})
    prior={r["url"] for r in saved_links(name,sources[name])}
    try:
        rows=discover(name,sources[name])
    except Exception as e:
        return [],name+" listing unavailable: "+str(e)[:85]
    if name=="Milaneo":
        if notify:
            notify(rows)
        return rows, f"Milaneo | {len(rows)} on the centre's public list"
    now=time.time()
    current={r["url"] for r in rows}
    need=[r for r in rows if r["url"] not in prior or by_url.get(r["url"],{}).get("checked",0)<now-7*86400]
    need.sort(key=lambda r:(r["url"] in prior,r["url"] in by_url,*order(r)))
    note=""
    for row in need[:limit]:
        try:
            item=parse(row,get(row['url']))
        except Exception as exc:
            code=getattr(exc.__cause__,"code",None)
            if code not in (404,410,301,302,307,308):
                note="stopped: "+str(exc)[:90]
                break
            item=None
        by_url[row["url"]]={"checked":time.time(),"job":item}
        save(cache,by_url)
        if notify and item:
            notify([item])
    jobs=[v["job"] for u,v in by_url.items() if u in current and v["job"] and
          (not v["job"]["expires"] or v["job"]["expires"]>=date.today().isoformat())]
    return jobs,f"{name} | {len(jobs)} local candidates | {len(current-set(by_url))} pending | {note}"

def batch(notify=None):
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(lambda name: refresh(name,notify=notify),sources))

if __name__=="__main__":
    for jobs,msg in batch():
        print(msg,flush=True)

