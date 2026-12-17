"""Public local employer pages and company-specific feeds. No account or personal data."""
import json
import re
import html
import time
from listings import posting
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urljoin
from boards import CACHE, allowed_hosts, clean, get, read, save, exclude, role

PAGES = {
    "PULS": "https://www.puls-stuttgart.de/karriere",
    "VELS": "https://vels-stuttgart.de/jobangebot/",
    "Fun Sport Events": "https://fun-sport-events.de/jobs",
    "Schülerhilfe": "https://www.schuelerhilfe.de/standorte/stuttgart-nachhilfe/jobs/",
    # Wilhelma catering and other venues. One page lists every job with its venue coordinates.
    "Marché": "https://jobs.marche-international.com/Jobs",
}
OFFICES = {
    "FITSEVENELEVEN": ("fitseveneleven", "40 - Club Stuttgart Feuerbach", "Grazer Str. 22", "70469"),
    "inboundBUZZ": ("inboundbuzz", "Stuttgart", "Johannesstraße 39-45", "70176"),
    # Address from the posting's JobPosting data, checked 17 December 2026.
    "THOMAS SABO": ("thomassabo", "Shop Stuttgart, Marktplatz", "Marktplatz 12", "70173"),
    "Pepco": ("pepco", "Filiale Stuttgart-Milaneo", "Mailänder Platz 7", "70173"),
}
FEEDS = {name:f"https://{v[0]}.jobs.personio.de/xml?language=de" for name,v in OFFICES.items()}

def job(name,title,url,street,postcode,kind,posted=""):
    return dict(source=name,employer=name,title=title,url=url,city="Stuttgart",
                street=street,postcode=postcode,kind=kind,posted=posted)

def parse_page(name,body):
    url=PAGES[name]
    body=re.sub(r"<(script|style|footer|noscript)\b.*?</\1>"," ",body,flags=re.I|re.S)
    page=clean(body)
    if name=="Schülerhilfe":
        # A common application form serves several distinct advertised work sites.
        for district,street,pc in re.findall(
            r"Nachhilfe Jobs in Stuttgart-([\w-]+(?: Cannstatt)?) (.{3,55}?),\s*(70\d{3}) Stuttgart",page):
            yield job(name,"Nachhilfe · Honorarbasis · "+district,url+"#"+pc+"-"+district.replace(" ","-"),
                      street,pc,"Nebenjob")
    elif name=="PULS":
        headings=[clean(h) for h in re.findall(r"<h4\b[^>]*>(.*?)</h4>",body,re.I|re.S)]
        for title,terms in zip(headings,headings[1:]):
            match=re.match(r"(Servicekraft|Fitnesstrainer|Saunamitarbeiter)\b",title,re.I)
            if not match or not re.search("Minijob|Teilzeit|Werkstudent",terms,re.I):
                continue
            sauna=title.lower().startswith("sauna")
            kind="Minijob" if "minijob" in terms.lower() else "Teilzeit" if "teilzeit" in terms.lower() else "Student"
            branches=[("Mitte","Seidenstraße 20","70174")] if sauna else [
                ("Killesberg","Am Kochenhof 12","70192"),("Vaihingen","Schockenriedstraße 6","70565")]
            for branch,street,pc in branches:
                yield job(name,match[1]+" · "+branch,url+"#"+match[1]+"-"+branch,street,pc,kind)
    elif name=="VELS" and re.search(r"Routenbau.{0,70}Minijob",page,re.I):
        yield job(name,"Routenbau · Bouldern · Level 6",url,"Handwerkstraße 21","70565","Minijob")
    elif name=="Fun Sport Events":
        for block in re.split(r"<h3\b[^>]*>",body,flags=re.I)[1:]:
            title=clean(block.split("</h3>")[0])
            if "Lasertag" in title and re.search("Minijob|Teilzeit",clean(block),re.I):
                kind="Minijob" if re.search("Minijob",clean(block),re.I) else "Teilzeit"
                yield job(name,title,url,"Emerholzweg 73","70439",kind)

def personio(name,body):
    host,office,street,pc=OFFICES[name]
    for p in ET.fromstring(body).findall("position"):
        title=p.findtext("name") or ""
        key=p.findtext("id") or ""
        if p.findtext("office")!=office or not key.isdigit() or exclude.search(title):
            continue
        if "part-time" not in (p.findtext("schedule") or "") and not role.search(title):
            continue
        kind="Minijob" if "minijob" in title.lower() else "Student" if "student" in title.lower() else "Teilzeit"
        yield job(name,title,f"https://{host}.jobs.personio.de/job/{key}",street,pc,kind,
                  (p.findtext("createdAt") or "")[:10])

SG={name:"https://"+host+".softgarden.io/de/vacancies" for name,host in {
    "Jugendherberge BW":"jugendherberge-bw", "ONLY & SONS":"sonsgermany",
    "chicco di caffè":"chicco-di-caffe", "Weidemann":"weidemann-gebaeudemanagement",
    "ONLY Stores":"onlystores", "Studierendenwerk":"studierendenwerk-stuttgart",
    "KIKO Milano":"kiko",
}.items()}

# Only the two verified postings with incomplete titles need per-ID facts.
DETAILS={
    ("Jugendherberge BW","68778865"):("Haußmannstraße 27","70188","Minijob"),
    ("Weidemann","66861490"):("Böheimstraße 37","70199","Teilzeit"),
}

def job_details(body,title):
    """Only a single local work address and an explicit flexible contract qualify."""
    item=posting(body)
    location=item.get("jobLocation") or {}
    if isinstance(location,list):
        if len(location)!=1:
            return None
        location=location[0]
    addr=location.get("address") if isinstance(location,dict) else None
    if not isinstance(addr,dict) or not re.fullmatch(r"70\d{3}",str(addr.get("postalCode",""))):
        return None
    if not re.fullmatch(r"Stuttgart(?:[ -][\w -]+)?",addr.get("addressLocality") or "",re.I):
        return None
    forms=title+" "+str(item.get("employmentType",""))+" "+clean(item.get("description") or "")
    if re.search("mini.?job|geringfügig",forms,re.I):
        kind="Minijob"
    elif re.search("werkstudent|studentische aushilfe",forms,re.I):
        kind="Student"
    elif re.search("aushilfe|nebenjob",title,re.I):
        kind="Aushilfe"
    elif re.search("teilzeit|part[_ -]time",forms,re.I):
        kind="Teilzeit"
    else:
        return None
    return (clean(addr.get("streetAddress") or ""),str(addr["postalCode"]),kind,
            str(item.get("validThrough") or "")[:10])

def softgarden(name,body):
    if "matchElement" not in body:
        raise ValueError("No vacancy list found")
    root=SG[name]
    cache=CACHE/("worksites-"+urlsplit(root).hostname+".json")
    stored=read(cache,{})
    remaining=3
    for key,row in re.findall(r'class="matchElement"\s+id="job_id_(\d+)"(.*?)(?=class="matchElement"|\Z)',body,re.S):
        m=re.search(rf'href="([^"]*/job/{key}/[^"]*)"[^>]*>(.*?)</a>',row,re.S)
        if not m:
            continue
        link=urljoin(root,html.unescape(m[1]))
        title=clean(m[2])
        loc=[clean(x) for x in re.findall(r'class="location-view-item">([^<]*)',row)]
        if loc!=["Stuttgart"] or urlsplit(link).netloc!=urlsplit(root).hostname or exclude.search(title):
            continue
        details=DETAILS.get((name,key))
        if not details and role.search(title):
            kind="Minijob" if "minijob" in title.lower() else "Aushilfe" if "aushilf" in title.lower() else "Student" if "student" in title.lower() else "Teilzeit"
            if "milaneo" in title.lower():
                details=("Mailänder Platz 7","70173",kind)
            elif "stuttgart-vaihingen" in title.lower():
                details=("Vaihingen (district)","70563",kind)
            elif "stuttgart-weilimdorf" in title.lower():
                details=("Weilimdorf (district)","70499",kind)
            elif name=="KIKO Milano" and "stuttgart gerber" in title.lower():
                # Das Gerber store, from KIKO's official store locator (checked 17 December 2026).
                details=("Sophienstraße 21","70178",kind)
        if not details:
            stored_item=stored.get(key,{})
            if stored_item.get("time",0)<time.time()-7*86400 and remaining:
                remaining-=1
                try:
                    facts=job_details(get(link),title)
                except Exception as exc:
                    if getattr(exc.__cause__,"code",None) not in (301,302,307,308,404,410):
                        raise
                    facts=None
                stored_item=stored[key]={"time":time.time(),"facts":facts}
                save(cache,stored)
            details=stored_item.get("facts")
        if details:
            item=job(name,title,link,*details[:3])
            if len(details)>3:
                item["expires"]=details[3]
            yield item

# Newer softgarden career sites publish every job with its address in one schema.org DataFeed.
SGFEEDS={"L'Osteria":"https://losteria.career.softgarden.de/jobs.feed.json"}

def sg_feed(name,body):
    data=json.loads(body)
    if not isinstance(data,dict) or "dataFeedElement" not in data:
        raise ValueError("No job feed found")
    for entry in data["dataFeedElement"]:
        item=(entry or {}).get("item") or {}
        location=item.get("jobLocation") or {}
        if isinstance(location,list):
            if len(location)!=1:
                continue
            location=location[0]
        addr=location.get("address") if isinstance(location,dict) else None
        if not isinstance(addr,dict):
            continue
        postcode,city=str(addr.get("postalCode") or ""),clean(addr.get("addressLocality") or "")
        title,url=clean(item.get("title") or ""),str(item.get("url") or "")
        if not (re.fullmatch(r"7[0-3]\d{3}",postcode) and city and title and url.startswith("https://")) or exclude.search(title):
            continue
        types=" ".join(item.get("employmentType") or []) if isinstance(item.get("employmentType"),list) else str(item.get("employmentType") or "")
        forms=title+" "+types+" "+clean(item.get("description") or "")
        kind=("Minijob" if re.search("mini.?job|geringfügig",forms,re.I) else
              "Aushilfe" if re.search("aushilf",forms,re.I) else
              "Teilzeit" if re.search("teilzeit|part[_ -]time",forms,re.I) else None)
        if kind:
            yield dict(job(name,title,url,clean(addr.get("streetAddress") or ""),postcode,kind,
                           str(item.get("datePosted") or "")[:10]),city=city)

MARCHE_SKILLED=re.compile(r"\bkoch\b|köchin|bäcker|patisserie|betriebsbüro|küchenchef|souschef|chef de",re.I)

def marche(name,body):
    """Marché embeds its job list as JSON for the map. Detail pages carry no address, so only
    jobs with venue coordinates count; the commute check decides whether they are near."""
    m=re.search(r'new JobMap\(\s*L\.map\("job-map"\),\s*(\[.*?\])\s*[,)]',body,re.S)
    if not m:
        raise ValueError("Marché job list format changed")
    for item in json.loads(m[1]):
        title,sub=clean(str(item.get("Title") or "")),clean(str(item.get("SubTitle") or ""))
        geo=(item.get("GeoLocation") or {}).get("coordinates") or []
        key,slug=str(item.get("Id") or ""),str(item.get("UrlEncodedTitle") or "")
        forms=title+" "+sub
        if len(geo)!=2 or not key.isdigit() or not slug or exclude.search(title) or MARCHE_SKILLED.search(title):
            continue
        if not role.search(forms) and not re.search(r"service|kasse|barista|küchenhilfe|spül|kellner",title,re.I):
            continue
        kind=("Minijob" if re.search("mini.?job|geringfügig",forms,re.I) else
              "Student" if re.search("student",forms,re.I) else
              "Aushilfe" if re.search("aushilf",forms,re.I) else
              "Teilzeit" if re.search("teilzeit",forms,re.I) else None)
        if not kind:
            continue
        place=clean(str(item.get("Location") or ""))
        postcode=re.search(r"\b(\d{5})\b",place)
        row=job(name,title,f"https://jobs.marche-international.com/Job/{key}/{slug}",
                place if postcode else "",postcode[1] if postcode else "",kind)
        row.update(city=re.sub(r".*\d{5}\s*","",place) or place,lat=geo[1],lon=geo[0])
        yield row

# NORDSEE (rexx) publishes every job in one Atom feed. Only entries naming a "Standort" with a
# street and postcode have a verified workplace. The site has no robots.txt (it redirects).
NORDSEE={"NORDSEE":"https://karriere.nordsee.com/de/rss_generator-rss0.php?unit=nordsee&lang=de"}

def nordsee(name,body):
    ns={"a":"http://www.w3.org/2005/Atom"}
    root=ET.fromstring(body)
    if not root.tag.endswith("feed"):
        raise ValueError("NORDSEE feed format changed")
    for entry in root.findall("a:entry",ns):
        title=clean(entry.findtext("a:title",default="",namespaces=ns))
        link=entry.find("a:link",ns)
        url=link.get("href","") if link is not None else ""
        summary=clean(entry.findtext("a:summary",default="",namespaces=ns))
        where=re.search(r"Standort:\s*(?:[^,]{0,60},\s*)?([^,]{3,60}?),\s*(7[0-3]\d{3})\s+([A-ZÄÖÜ][\wäöüß .-]{1,40}?)\s*(?=\(|Arbeitszeit|Vergütung|$)",summary)
        if not (where and url.startswith("https://karriere.nordsee.com/")) or exclude.search(title):
            continue
        kind=("Minijob" if re.search("mini.?job|geringfügig",title,re.I) else
              "Aushilfe" if re.search("aushilf",title,re.I) else
              "Teilzeit" if re.search("teilzeit",title+" "+summary,re.I) else None)
        if kind:
            yield dict(job(name,title,url,where[1].strip(),where[2],kind),city=where[3].strip())

# JOIN company pages embed their jobs and offices as JSON. Only companies with one office in
# the area qualify, so every job has that office as its workplace.
JOIN={"ISOPI":"https://join.com/companies/isopi",
      "Stuttgarterfeen Catering":"https://join.com/companies/stuttgarterfeen-catering"}

def join_page(name,body):
    m=re.search(r'<script[^>]*id="island-page-data"[^>]*>(.*?)</script>',body,re.S)
    if not m:
        raise ValueError("JOIN page format changed")
    page=json.loads(m[1]).get("pageData") or {}
    company=page.get("company") or {}
    offices=company.get("offices") or []
    if len(offices)!=1 or not re.fullmatch(r"7[0-3]\d{3}",str(offices[0].get("postalCode") or "")):
        return
    office=offices[0]
    street=clean(f'{office.get("streetName") or ""} {office.get("streetNumber") or ""}')
    domain=str(company.get("domain") or urlsplit(JOIN[name]).path.rsplit("/",1)[-1])
    for item in (page.get("jobs") or {}).get("items") or []:
        title=clean(str(item.get("title") or ""))
        contract=str((item.get("employmentType") or {}).get("name") or "")
        city=(item.get("city") or {}).get("cityName") or ""
        if not item.get("idParam") or exclude.search(title) or city!=office.get("cityName"):
            continue
        forms=title+" "+contract
        kind=("Minijob" if re.search("mini.?job|geringfügig",forms,re.I) else
              "Student" if re.search("werkstudent|student",forms,re.I) else
              "Aushilfe" if re.search("aushilf",forms,re.I) else
              "Teilzeit" if re.search("teilzeit|part.?time",forms,re.I) else None)
        if kind:
            yield dict(job(name,title,f"https://join.com/companies/{domain}/{item['idParam']}",street,
                           str(office["postalCode"]),kind),city=city)

def refresh_family(group,offline,notify=None):
    result=[]
    paused=False
    for name,url in group.items():
        path=CACHE/("extra-"+urlsplit(url).hostname+".json")
        rows=read(path,[])
        status="saved" if offline else "platform paused, saved"
        if not (offline or paused):
            try:
                parse=personio if name in FEEDS else softgarden if name in SG else sg_feed if name in SGFEEDS else marche if name=="Marché" else nordsee if name in NORDSEE else join_page if name in JOIN else parse_page
                rows=list(parse(name,get(url)))
                save(path,rows)
                status="checked"
            except Exception as exc:
                status="saved only · "+str(exc)[:90]
                paused=True
        if notify and status=="checked":
            notify(rows)
        result.append((name,rows,f"{name} · {len(rows)} {status}"))
    return result

def extra_rows(offline=False,notify=None):
    from agency import refresh_agency
    # softgarden list and feed sites share one pacing lane, so they run one after another.
    families=[{n:u} for n,u in PAGES.items()]+[FEEDS,{**SG,**SGFEEDS},NORDSEE,JOIN]
    with ThreadPoolExecutor(max_workers=4) as pool:
        agency=pool.submit(refresh_agency,offline,notify)
        rows=[row for result in pool.map(lambda g:refresh_family(g,offline,notify),families) for row in result]
        return rows+agency.result()

allowed_hosts.update(urlsplit(u).hostname for u in {**PAGES,**FEEDS,**SG,**SGFEEDS,**NORDSEE,**JOIN}.values())

