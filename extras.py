"""Public local employer pages and company-specific feeds. No account or personal data."""
import json
import re
import html
import time
from listings import posting
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urljoin, unquote
from boards import CACHE, allowed_hosts, clean, get, read, save, exclude, role

PAGES = {
    "PULS": "https://www.puls-stuttgart.de/karriere",
    "VELS": "https://vels-stuttgart.de/jobangebot/",
    "Fun Sport Events": "https://fun-sport-events.de/jobs",
    "Schülerhilfe": "https://www.schuelerhilfe.de/standorte/stuttgart-nachhilfe/jobs/",
    # Wilhelma catering and other venues. One page lists every job with its venue coordinates.
    "Marché": "https://jobs.marche-international.com/Jobs",
    # Württembergische Landesbibliothek: postings are PDFs linked from its staff page.
    "WLB": "https://www.wlb-stuttgart.de/ueber-uns/personal",
    # Student union of Uni Stuttgart: its own paid student jobs (café, copy shop, IT) on campus.
    "stuvus": "https://stuvus.uni-stuttgart.de/offene-stellen/",
}
OFFICES = {
    "FITSEVENELEVEN": ("fitseveneleven", "40 - Club Stuttgart Feuerbach", "Grazer Str. 22", "70469"),
    "inboundBUZZ": ("inboundbuzz", "Stuttgart", "Johannesstraße 39-45", "70176"),
    # Address from the posting's JobPosting data, checked 17 December 2026.
    "THOMAS SABO": ("thomassabo", "Shop Stuttgart, Marktplatz", "Marktplatz 12", "70173"),
    "Pepco": ("pepco", "Filiale Stuttgart-Milaneo", "Mailänder Platz 7", "70173"),
    # Store inside Breuninger, 4th floor (Westwing newsroom and store page, checked 17 December 2026).
    "Westwing": ("westwing", "Stuttgart Store", "Marktstraße 1-3", "70173"),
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
    elif name=="WLB":
        # Address from the library's own page (Konrad-Adenauer-Straße 10, checked 17 December 2026).
        for href,label in re.findall(r'<a href="(/fileadmin/[^"]*/Stellenangebote/[^"]+\.pdf)"[^>]*>(.*?)</a>',body,re.S):
            title=clean(label)
            if exclude.search(title) or not re.search(r"hilfskr|aushilf|hiwi|studentisch|empfang|buchordnung|verpackung|magazin",title,re.I):
                continue
            kind="Student" if re.search(r"studentisch|hiwi",title,re.I) else "Aushilfe"
            yield job(name,title[:1].upper()+title[1:],urljoin(url,href),"Konrad-Adenauer-Straße 10","70173",kind)
    elif name=="stuvus":
        # Address from the stuvus legal notice (Pfaffenwaldring 5c, checked 17 December 2026).
        m=re.search(r"bezahlte Stellen bei stuvus\s*</h\d>(.*?)(?:<h\d|</div>)",body,re.S|re.I)
        if not m:
            raise ValueError("stuvus page format changed")
        section=m[1]
        items=re.findall(r"<li[^>]*>(.*?)</li>",section,re.S) or re.findall(r"<p[^>]*>(.*?)</p>",section,re.S)
        for item in items:
            # Never carry contact addresses into alerts; applicants follow the page link.
            title=re.sub(r"\S+@\S+","",clean(item))
            title=re.sub(r"[,;.]?\s*(?:Bewerbung|Kontakt|bei Interesse)\b.*$","",title,flags=re.I).strip(" -:,;")
            if len(title)<6 or re.fullmatch(r"(?:derzeit|aktuell)?\s*keine\.?",title,re.I) or exclude.search(title):
                continue
            pdf=re.search(r'href="([^"]+\.pdf)"',item)
            link=urljoin(url,pdf[1]) if pdf else url+"#"+re.sub(r"[^a-z0-9]+","-",title.lower())[:60]
            kind="Minijob" if re.search("mini.?job",title,re.I) else "Aushilfe" if re.search("aushilf",title,re.I) else "Student"
            yield job(name,title[:120],link,"Pfaffenwaldring 5c","70569",kind)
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
    "KIKO Milano":"kiko", "McPaper":"mcpaper", "Hans im Glück":"hans-im-glueck-eigenbetriebe",
}.items()}

# Only the two verified postings with incomplete titles need per-ID facts.
DETAILS={
    ("Jugendherberge BW","68778865"):("Haußmannstraße 27","70188","Minijob"),
    ("Weidemann","66861490"):("Böheimstraße 37","70199","Teilzeit"),
}

# Towns around Stuttgart that the commute check can place. softgarden lists give only the town.
AREA_TOWNS=re.compile(r"(?:Stuttgart|Fellbach|Ludwigsburg|Kornwestheim|Waiblingen|Esslingen|Remseck|Korntal"
                      r"|Leinfelden|Echterdingen|Filderstadt|Ostfildern|Ditzingen|Gerlingen|Leonberg"
                      r"|Böblingen|Sindelfingen|Kernen|Weinstadt|Möglingen|Asperg|Bietigheim)\b",re.I)

def job_details(body,title):
    """Only a single local work address and an explicit flexible contract qualify."""
    item=posting(body)
    location=item.get("jobLocation") or {}
    if isinstance(location,list):
        if len(location)!=1:
            return None
        location=location[0]
    addr=location.get("address") if isinstance(location,dict) else None
    if not isinstance(addr,dict) or not re.fullmatch(r"7[0-3]\d{3}",str(addr.get("postalCode",""))):
        return None
    town=clean(addr.get("addressLocality") or "")
    if not AREA_TOWNS.match(town):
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
            str(item.get("validThrough") or "")[:10],town)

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
        if len(loc)!=1 or not AREA_TOWNS.match(loc[0]) or urlsplit(link).netloc!=urlsplit(root).hostname or exclude.search(title):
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
            if len(details)>4 and details[4]:
                item["city"]=details[4]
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

# Recruitee career sites publish every offer with its locations in a public JSON API.
RECRUITEE={"60 Seconds to Napoli":"https://60secondstonapoli.recruitee.com/api/offers/"}

def recruitee(name,body):
    data=json.loads(body)
    if not isinstance(data,dict) or "offers" not in data:
        raise ValueError("No Recruitee offers found")
    for offer in data["offers"]:
        if offer.get("status") not in (None,"published") or offer.get("remote"):
            continue
        places=[p for p in offer.get("locations") or []
                if p.get("country_code")=="DE" and re.fullmatch(r"7[0-3]\d{3}",str(p.get("postal_code") or ""))]
        title=clean(str(offer.get("title") or ""))
        url=str(offer.get("careers_url") or "")
        # One work address only: an offer for several branches has no single workplace.
        if len(places)!=1 or len(offer.get("locations") or [])!=1 or not url.startswith("https://") or exclude.search(title):
            continue
        code=str(offer.get("employment_type_code") or "")
        forms=title+" "+code
        kind=("Minijob" if re.search("mini.?job|geringfügig",forms,re.I) else
              "Student" if re.search("werkstudent|student",forms,re.I) else
              "Aushilfe" if re.search("aushilf",forms,re.I) else
              "Teilzeit" if re.search("teilzeit|parttime|part.time",forms,re.I) else None)
        if kind:
            p=places[0]
            yield dict(job(name,title,url,clean(str(p.get("street") or "")),str(p["postal_code"]),kind,
                           str(offer.get("published_at") or "")[:10]),city=clean(str(p.get("city") or "")))

# Teamtailor career sites publish an RSS feed with each job's street and postcode.
TEAMTAILOR={"Five Guys":"https://jobs.fiveguys.de/jobs.rss"}

def teamtailor(name,body):
    ns={"tt":"https://teamtailor.com/locations"}
    root=ET.fromstring(body)
    if root.find("channel") is None:
        raise ValueError("Teamtailor feed format changed")
    for item in root.iter("item"):
        places=item.findall("tt:locations/tt:location",ns)
        title=clean(item.findtext("title") or "")
        url=(item.findtext("link") or "").strip()
        if len(places)!=1 or not url.startswith("https://") or exclude.search(title):
            continue
        p=places[0]
        postcode=(p.findtext("tt:zip",default="",namespaces=ns) or "").strip()
        if not re.fullmatch(r"7[0-3]\d{3}",postcode):
            continue
        forms=title+" "+clean(item.findtext("description") or "")
        kind=("Minijob" if re.search("mini.?job|geringfügig",forms,re.I) else
              "Aushilfe" if re.search("aushilf",forms,re.I) else
              "Teilzeit" if re.search("teilzeit",forms,re.I) else None)
        if kind:
            yield dict(job(name,title,url,clean(p.findtext("tt:address",default="",namespaces=ns)),postcode,kind),
                       city=clean(p.findtext("tt:city",default="",namespaces=ns)))

# RSG Group (McFIT, JOHN REED) on rexx: about 300 jobs over up to three large list pages. The list
# gives title and town; each local job's own page gives the studio address. Lists are read at most
# every three hours and each studio's details are kept for a week, so few requests are made.
RSG={"RSG Group":"https://jobs.rsggroup.com/stellenangebote.html"}
RSG_EVERY=3*3600

def rsg_list(body):
    rows=re.findall(r'<a target="_self" href="(https://jobs\.rsggroup\.com/[^"]+-de-j\d+\.html)">(.*?)</a>\s*'
                    r'<div id="job_teaser">(.*?)</div>.*?fa-map-marker[^>]*></i>([^<]*)<',body,re.S)
    if "joboffer_container" not in body:
        raise ValueError("RSG job list format changed")
    return [(url,clean(title),clean(studio),clean(town)) for url,title,studio,town in rows]

def rsg(name,saved):
    url=RSG[name]
    cache=CACHE/"worksites-jobs.rsggroup.com.json"
    stored=read(cache,{})
    if stored.get("listed",0)>time.time()-RSG_EVERY:
        yield from saved
        return
    found=[]
    for start in (0,100,200):
        rows=rsg_list(get(url if not start else url+"?start="+str(start)))
        found+=rows
        if len(rows)<100:
            break
    remaining=6
    facts=stored.setdefault("jobs",{})
    for link,title,studio,town in found:
        if not AREA_TOWNS.match(town) or exclude.search(title) or not role.search(title):
            continue
        known=facts.get(link,{})
        if known.get("time",0)<time.time()-7*86400 and remaining:
            remaining-=1
            try:
                details=job_details(get(link),title)
            except Exception as exc:
                if getattr(exc.__cause__,"code",None) not in (301,302,307,308,404,410):
                    raise
                details=None
            known=facts[link]={"time":time.time(),"facts":details}
            save(cache,stored)
        details=known.get("facts")
        if details:
            item=dict(job(name,title,link,*details[:3]),employer=studio or name)
            if len(details)>4 and details[4]:
                item["city"]=details[4]
            yield item
    stored["listed"]=time.time()
    save(cache,stored)

def cached_details(name,host,candidates,limit=3):
    """Open each local job's own page once a week for its JobPosting address and contract."""
    cache=CACHE/("worksites-"+host+".json")
    stored=read(cache,{})
    remaining=limit
    for link,title in candidates:
        known=stored.get(link,{})
        if known.get("time",0)<time.time()-7*86400 and remaining:
            remaining-=1
            try:
                facts=job_details(get(link),title)
            except Exception as exc:
                if getattr(exc.__cause__,"code",None) not in (301,302,307,308,404,410):
                    raise
                facts=None
            known=stored[link]={"time":time.time(),"facts":facts}
            save(cache,stored)
        details=known.get("facts")
        if details:
            item=job(name,title,link,*details[:3])
            if len(details)>4 and details[4]:
                item["city"]=details[4]
            yield item

# Aramark (onlyfy): stadium and event catering. List cards give title and town; the job's own
# page gives the postcode (the stadium has no street on the page).
ARAMARK={"Aramark":"https://aramark.onlyfy.jobs/de"}

def aramark(name,first):
    pages=[first]
    for page in (2,3):
        if len(re.findall(r'data-testid="job-card"',pages[-1]))<10:
            break
        pages.append(get(ARAMARK[name]+"?page="+str(page)))
    candidates=[]
    for body in pages:
        if 'data-testid="job-card"' not in body and "jobsData" not in body:
            raise ValueError("onlyfy list format changed")
        for card in re.findall(r'<a[^>]*data-testid="job-card".*?</a>',body,re.S):
            title=html.unescape(re.search(r'aria-label="([^"]*)"',card)[1])
            href=re.search(r'href="(/de/job/[a-z0-9]+)',card)
            info=clean(re.search(r'data-testid="job-more-info"[^>]*>(.*?)</',card,re.S)[1]) if 'job-more-info' in card else ""
            town=info.split("|")[0].strip()
            if href and AREA_TOWNS.match(town) and role.search(title+" "+info) and not exclude.search(title):
                candidates.append(("https://aramark.onlyfy.jobs"+href[1],clean(title)))
    yield from cached_details(name,"aramark.onlyfy.jobs",candidates)

# Gepp's Food: Personio HTML board (its XML feed is switched off). Office is in the job's meta line.
GEPPS={"Gepp's Food":"https://gepps-food-gmbh.jobs.personio.de/"}

def gepps(name,body):
    if "job-box" not in body:
        raise ValueError("Personio board format changed")
    candidates=[]
    for href,block in re.findall(r'<a[^>]*job-box[^>]*href="(/job/\d+)"[^>]*>(.*?)</a>',body,re.S):
        title=clean(re.search(r'jb-title[^>]*>(.*?)</h3>',block,re.S)[1]) if "jb-title" in block else ""
        meta=" | ".join(clean(x) for x in re.findall(r'<span class="page_jobMetaText[^"]*"[^>]*>(.*?)</span>',block,re.S))
        if AREA_TOWNS.search(title+" "+meta) and role.search(title+" "+meta) and not re.search("initiativ",title,re.I) and not exclude.search(title):
            candidates.append(("https://gepps-food-gmbh.jobs.personio.de"+href,title))
    yield from cached_details(name,"gepps-food-gmbh.jobs.personio.de",candidates)

# apetito catering: one JSON file with every vacancy, its schedule codes and the client site
# (school or company canteen) with postcode and coordinates.
APETITO={"apetito catering":"https://karriere.apetito-catering.de/map-data.json"}
APETITO_MINI={"3","8"}
APETITO_PART={"2","4","6","7","12"}

def apetito(name,body):
    data=json.loads(body)
    if not isinstance(data,dict) or "vacancy" not in data or "location" not in data:
        raise ValueError("apetito job data format changed")
    places=data["location"]
    for item in data["vacancy"].values():
        codes={k for k,v in (item.get("schedule") or {}).items() if v}
        kind="Minijob" if codes&APETITO_MINI else "Teilzeit" if codes&APETITO_PART else None
        sites=[places.get(k) for k,v in (item.get("location") or {}).items() if v]
        markup=str(item.get("listItemMarkup") or "")
        link=re.search(r'href="(/stellenangebot/[^"]+)"',markup)
        title=clean(re.search(r"<h3>(.*?)</h3>",markup,re.S)[1]) if "<h3>" in markup else ""
        if not (kind and link and title) or len(sites)!=1 or not sites[0] or exclude.search(title) or MARCHE_SKILLED.search(title):
            continue
        site=sites[0]
        if not re.fullmatch(r"7[0-3]\d{3}",str(site.get("zip") or "")) or site.get("latitude") is None:
            continue
        row=job(name,title,"https://karriere.apetito-catering.de"+link[1],clean(str(site.get("name") or "")),str(site["zip"]),kind)
        row.update(city=clean(str(site.get("city") or "")),lat=site["latitude"],lon=site["longitude"])
        yield row

# Decathlon (Digital Recruiters): its sitemap names each job with title words, postcode and town.
# The store's postcode is the workplace; there is one Decathlon store per postcode here.
DECATHLON={"Decathlon":"https://joinus.decathlon-karriere.de/de/sitemap.xml"}

def decathlon(name,body):
    if "<urlset" not in body:
        raise ValueError("Decathlon sitemap format changed")
    for url in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>",body):
        m=re.search(r"/de/annonce/(\d+)-(.+)-(7[0-3]\d{3})-([a-z-]+)/?$",url)
        if not m:
            continue
        words=m[2].replace("-"," ")
        if exclude.search(words) or not role.search(words):
            continue
        kind=("Minijob" if "minijob" in words else "Student" if "student" in words else
              "Aushilfe" if "aushilf" in words else "Teilzeit")
        title=re.sub(r"\bmw[xd]\b","(m/w/x)",words).replace("verkaufer","Verkäufer").strip()
        title=title[:1].upper()+title[1:]
        yield dict(job(name,title,url,"",m[3],kind),city=m[4].replace("-"," ").title())

# Søstrene Grene (Emply): its search page embeds the ten newest vacancies with store address and
# closing date. Further pages need a POST, so only these ten are read; checks run often enough.
SOSTRENE={"Søstrene Grene":"https://jobs.sostrenegrene.com/de/stellen-suchen"}

def sostrene(name,body):
    text=body.replace('\\"','"')
    if '"shortId"' not in text:
        raise ValueError("Søstrene Grene job list format changed")
    pattern=(r'"title":"([^"]*)","titleAsUrl":"([^"]+)"[^{}]*?"deadline":(?:"([^"]*)"|null),'
             r'"department":"([^"]*)","location":"([^"]*)","shortId":"([a-z0-9]+)"')
    for title,slug,deadline,store,place,short in re.findall(pattern,text):
        title=clean(title)
        parts=[x.strip() for x in place.split(",")]
        if len(parts)<3 or not re.fullmatch(r"7[0-3]\d{3}",parts[1]) or exclude.search(title):
            continue
        kind=("Minijob" if re.search("mini.?job|geringfügig",title,re.I) else
              "Aushilfe" if re.search("aushilf",title,re.I) else
              "Teilzeit" if re.search("teilzeit",title,re.I) else None)
        if kind:
            item=dict(job(name,title,f"https://jobs.sostrenegrene.com/de/ad/{slug}/{short}",parts[0],parts[1],kind),
                      city=parts[2])
            if deadline:
                item["expires"]=deadline[:10]
            yield item

# Bauhaus (SuccessFactors): the sitemap links read /job/<Town>-<Title>-<postcode>/<id>/.
BAUHAUS={"Bauhaus":"https://bewerben.bauhaus.info/sitemap.xml"}

def bauhaus(name,body):
    if "<urlset" not in body:
        raise ValueError("Bauhaus sitemap format changed")
    for url in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>",body):
        m=re.search(r"/job/(.+)-(7[0-3]\d{3})/\d+/?$",unquote(url))
        if not m:
            continue
        slug=m[1].replace("-"," ")
        town=AREA_TOWNS.match(slug)
        if not town or exclude.search(slug) or not role.search(slug):
            continue
        title=re.sub(r"\(mwd\)","(m/w/d)",slug[town.end():]).strip()
        kind=("Minijob" if re.search("mini.?job|geringf",slug,re.I) else
              "Student" if re.search("student",slug,re.I) else
              "Aushilfe" if re.search("aushilf",slug,re.I) else "Teilzeit")
        yield dict(job(name,title,url,"",m[2],kind),city=town[0])

# Action: its vacancy sitemap names no town, so local jobs are found by opening the newest sales
# job pages, at most six per check; each page's address is kept for a week.
ACTION={"Action":"https://de.action.jobs/sitemap-vacancies.xml"}

def action(name,body):
    if "<urlset" not in body:
        raise ValueError("Action sitemap format changed")
    items=re.findall(r"<loc>\s*([^<\s]+)\s*</loc>\s*(?:<lastmod>\s*([^<\s]+)\s*</lastmod>)?",body)
    jobs=[]
    for url,modified in items:
        slug=url.rsplit("/",1)[-1]
        if not re.match(r"(?:minijob-)?verkaufer|aushilf|minijob",slug) or exclude.search(slug.replace("-"," ")):
            continue
        jobs.append((modified,url,re.sub(r"-e\d+$","",slug)))
    jobs.sort(reverse=True)
    candidates=[(url,slug.replace("-mwd"," (m/w/d)").replace("-"," ").replace("verkaufer","Verkäufer").capitalize())
                for _,url,slug in jobs]
    yield from cached_details(name,"de.action.jobs",candidates,limit=6)

def refresh_family(group,offline,notify=None):
    result=[]
    paused=False
    for name,url in group.items():
        path=CACHE/("extra-"+urlsplit(url).hostname+".json")
        rows=read(path,[])
        status="saved" if offline else "platform paused, saved"
        if not (offline or paused):
            try:
                parse=personio if name in FEEDS else softgarden if name in SG else sg_feed if name in SGFEEDS else marche if name=="Marché" else nordsee if name in NORDSEE else join_page if name in JOIN else recruitee if name in RECRUITEE else teamtailor if name in TEAMTAILOR else aramark if name in ARAMARK else gepps if name in GEPPS else apetito if name in APETITO else decathlon if name in DECATHLON else sostrene if name in SOSTRENE else bauhaus if name in BAUHAUS else action if name in ACTION else parse_page
                rows=list(rsg(name,rows)) if name in RSG else list(parse(name,get(url)))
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
    families=[{n:u} for n,u in PAGES.items()]+[{**FEEDS,**GEPPS},{**SG,**SGFEEDS},NORDSEE,JOIN,RECRUITEE,TEAMTAILOR,RSG,ARAMARK,APETITO,DECATHLON,SOSTRENE,BAUHAUS,ACTION]
    with ThreadPoolExecutor(max_workers=4) as pool:
        agency=pool.submit(refresh_agency,offline,notify)
        rows=[row for result in pool.map(lambda g:refresh_family(g,offline,notify),families) for row in result]
        return rows+agency.result()

allowed_hosts.update(urlsplit(u).hostname for u in {**PAGES,**FEEDS,**SG,**SGFEEDS,**NORDSEE,**JOIN,**RECRUITEE,**TEAMTAILOR,**RSG,**ARAMARK,**GEPPS,**APETITO,**DECATHLON,**SOSTRENE,**BAUHAUS,**ACTION}.values())

