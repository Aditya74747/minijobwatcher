"""Small, local-only career board readers. Only the public results and selected nearby job pages."""
from pathlib import Path
import json
import re
import html
import threading
import time
import urllib.request
from urllib.parse import urlsplit, urljoin, unquote
from robots import RobotFileParser  # CPython 3.14 copy, same reading on every Python
import polite_http as http

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache"
CACHE.mkdir(exist_ok=True)
http.RETRY_DELAYS = ()
http.set_min_gap(9)
http.USER_AGENT = "MiniJobwatcher/1.0 (local Stuttgart job alerts)"
UA = "MiniJobwatcher"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

urllib.request.install_opener(urllib.request.build_opener(NoRedirect))
sources = {
    "Milaneo": "https://www.milaneo.com/jobs/",
    "REWE": "https://karriere.rewe.de/sitemap.xml",
    "PENNY": "https://karriere.penny.de/sitemap.xml",
    "Lidl": "https://jobs.lidl.de/sitemap-jobs.xml",
    "REWE Group": "https://jobs.rewe-group.com/sitemap.xml",
    "ALDI SÜD": "https://jobs.aldi-sued.de/search/?q=&locationsearch=Stuttgart",
    "Kaufland": "https://jobs.kaufland.com/search/?q=&locationsearch=Stuttgart&startrow=25",
    # Student staffing agency. Each posting names its own work postcode.
    "Studyheads": "https://studyheads.de/sitemap.xml",
    # Drugstore chain. The index points to a vacancies sitemap whose links name the town.
    "Rossmann": "https://jobs.rossmann.de/sitemap.xml",
}
allowed_hosts = {urlsplit(u).hostname for u in sources.values()}
towns = ("stuttgart", "fellbach", "ludwigsburg", "kornwestheim", "waiblingen",
         "esslingen-am-neckar", "remseck-am-neckar", "korntal-muenchingen",
         "leinfelden-echterdingen", "ditzingen", "gerlingen",
         "boeblingen", "sindelfingen", "ostfildern", "kernen-im-remstal", "weinstadt")
area = re.compile(r"-(?:" + "|".join(towns) + r")(?:-|[.]html)")
# Studyheads slugs end in "-in-<town>/<uuid>".
studyheads_area = re.compile(r"-in-(?:" + "|".join(towns) + r")(?:-|/)")
role = re.compile(r"minijob|mini-job|aushilf|nebenjob|studentenjob|studentische|werkstudent|teilzeit|warenverr[aä]|aushilfe|geringf[uü]|ferienjob|kurzfristig|student-job|teil-zeit",re.I)
exclude = re.compile(r"ausbildung|duales-studium|praktik|trainee|leiter|leitung|manager|studium-|fachkraft|metzger|fleischer|abiturienten|stellvertret|fachverk[aä]|techniker|spezialist|referent|berufskraftfahrer|(?<!haus)meister|professional|senior|erzieher|pflegedienst|pflegefach|buchhalter|controller|assistenz-der|koordinator|und.umgebung",re.I)
priority = re.compile(r"mini.?job|aushilf|student|nebenjob|ferienjob|geringf",re.I)

def read(path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default

_save_lock = threading.Lock()

def save(path, data):
    # One save at a time: sources in parallel threads share pacing files, and Windows refuses
    # to replace a file that another thread is replacing.
    with _save_lock:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        for attempt in range(5):
            try:
                tmp.replace(path)
                return
            except PermissionError:
                # Windows: a virus scanner or indexer can hold a fresh file for a moment.
                if attempt == 4:
                    raise
                time.sleep(0.05 * (attempt + 1))

def get(url):
    parsed = urlsplit(url)
    host = parsed.hostname
    if host not in allowed_hosts or parsed.scheme != "https" or parsed.netloc != host:
        raise ValueError("Unexpected origin")
    path = CACHE / (host + ".json")
    site = read(path,{})
    if site.get("pause",0)>time.time():
        raise RuntimeError("paused until "+time.strftime("%Y-%m-%d %H:%M",time.localtime(site["pause"])))
    # Keep shared hosting providers in a single slow lane, including across runs.
    family=next((suffix for suffix in ("jobs.personio.de","softgarden.io","softgarden.de") if host.endswith("."+suffix)),None)
    if family=="softgarden.de":
        family="softgarden.io"  # career.softgarden.de sites are the same platform and share its lane
    lane_path=CACHE/("lane-"+family+".json") if family else None
    lane=read(lane_path,{}) if family else {}
    if lane.get("pause",0)>time.time():
        raise RuntimeError("platform paused")
    def visit(addr, delay):
        time.sleep(max(0,max(site.get("last",0),lane.get("last",0))+delay-time.time()))
        site["last"]=time.time()
        if family:
            lane["last"]=site["last"]
            save(lane_path,lane)
        save(path,site)
        try:
            data = http.get_text(addr,timeout=22)
            if re.search(r"<title[^>]*>[^<]*(access denied|just a moment|captcha|verify you are human|attention required)",data,re.I):
                raise RuntimeError("challenge")
            return data
        except Exception as exc:
            code = getattr(exc.__cause__, "code", None)
            if code not in (404,410,301,302,307,308):
                headers = getattr(exc.__cause__, "headers", {}) or {}
                retry = headers.get("Retry-After","")
                pause = 86400 if code in (401,403,429) or "challenge" in str(exc) else 3600
                if retry.isdigit():
                    pause=max(pause,int(retry))
                elif retry:
                    from email.utils import parsedate_to_datetime
                    try:
                        pause=max(pause,parsedate_to_datetime(retry).timestamp()-time.time())
                    except (ValueError,TypeError):
                        pass
                site["pause"]=time.time()+pause
                if family:
                    lane["pause"]=site["pause"]
                    save(lane_path,lane)
                save(path,site)
            raise
    if site.get("checked",0)<time.time()-86400:
        try:
            robots=visit("https://"+host+"/robots.txt",10)
        except Exception as exc:
            # RFC 9309: a missing robots.txt (4xx) means no rules. A redirect is not followed,
            # and here it led to a web page (NORDSEE), so it also means no rules. Refusals
            # (401, 403, 429) and server errors still pause the host in visit().
            if getattr(exc.__cause__,"code",None) not in (301,302,307,308,404,410):
                raise
            robots=""
        if "<html" in robots.lower():
            raise ValueError("Unclear site rules")
        site.update(checked=time.time(),robots=robots)
        save(path,site)
    bot=RobotFileParser()
    bot.parse(site["robots"].splitlines())
    if not all(bot.can_fetch(a,url) for a in (UA,"*")):
        raise ValueError("Site rules exclude the URL")
    wait=max(10,bot.crawl_delay(UA) or 0,bot.crawl_delay("*") or 0)
    return visit(url,wait)

def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>"," ",s)).split())

def page_links(name,src):
    path=CACHE/("links-"+("p25-" if "startrow=25" in src else "p0-" if "startrow=0" in src else "")+urlsplit(src).hostname+".json")
    text=get(src)
    links={}
    if name=="Milaneo":
        pieces=re.findall(r'<article[^>]+tsr-solid--job[^>]*>(.*?)</article>',text,re.S)
        if not pieces:
            raise ValueError("Milaneo listing format changed")
        results=[]
        for piece in pieces:
            m=re.search(r'href="(https://www[.]milaneo[.]com/jobs/[\w-]+-j(\d+)/)"',piece)
            title=re.search(r'class="tsr__title"[^>]*>(.+?)</h3>',piece,re.S)
            day=re.search(r'(\d\d)[.](\d\d)[.](20\d\d)',piece)
            category=re.search(r'class="tsr__category"[^>]*>(.+?)</div>',piece,re.S)
            if not (m and title):
                continue
            label=clean(title[1])
            tag=(clean(category[1]) if category else '')+" "+label
            if not role.search(tag) or exclude.search(tag):
                continue
            posted="-".join(reversed(day.groups())) if day else ""
            kind="Minijob" if "minijob" in tag.lower() else "Aushilfe" if "aushilf" in tag.lower() else "Teilzeit"
            store={"130719":"Chidoba","130442":"Intimissimi","130125":"Swarovski","129971":"Walbusch"}.get(m[2],"Milaneo")
            results.append(dict(source=name,employer=store,url=m[1],title=label,kind=kind,posted=posted,
                          street="Mailänder Platz 7",city="Stuttgart",postcode="70173",expires=""))
        save(path,results)
        return results
    if src.endswith(".xml") and "<sitemapindex" in text:
        child=re.search(r"<loc>([^<]*sitemap=vacancies[^<]*)</loc>",text)
        if not child:
            raise ValueError("No vacancies sitemap in the index")
        text=get(html.unescape(child[1]))
    if src.endswith(".xml"):
        for segment in text.split("<url>")[1:]:
            match=re.search(r"<loc>(.*?)</loc>",segment)
            if not match:
                continue
            u=html.unescape(match[1]).split("?")[0]
            slug=unquote(urlsplit(u).path).lower()
            local=studyheads_area if name=="Studyheads" else area
            if not ("/jobs/" in slug or "/stellenanzeige/" in slug) or not local.search(slug):
                continue
            mod=re.search(r"<lastmod>([\d-]+)",segment)
            links[u]=mod[1] if mod else ""
    else:
        for ref in re.findall(r'href="([^"]*/job/[^"]+)"',text,re.I):
            if "/stuttgart-" in ref.lower():
                links[urljoin(src,html.unescape(ref)).split("?")[0]]=""
    if not links:
        raise ValueError("No local links, check board")
    rows=[]
    for url,updated in links.items():
        slug=unquote(urlsplit(url).path).lower()
        check_hours=name in ("REWE","PENNY") and re.search("kassierer|verkaeufer|reinigungskraft|marktmitarbeiter",slug)
        if urlsplit(url).hostname!=urlsplit(src).hostname or not (role.search(slug) or check_hours) or exclude.search(slug):
            continue
        if name=="Lidl" and not re.search(r"-(?:"+"|".join(towns)+r")-\d+/?$",slug):
            continue
        rows.append(dict(source=name,url=url,updated=updated))
    rows.sort(key=lambda r:(bool(priority.search(unquote(r["url"]))), "stuttgart-" in r["url"].lower(),r["updated"]),reverse=True)
    save(path,rows)
    return rows

def saved_links(name,src):
    parts=["p0-","p25-"] if name=="Kaufland" else [""]
    return [row for part in parts for row in read(CACHE/("links-"+part+urlsplit(src).hostname+".json"),[])]

def discover(name,src):
    rows=page_links(name,src)
    if name=="Kaufland":
        rows=page_links(name,src.replace("startrow=25","startrow=0"))+rows
    return list({r['url']:r for r in rows}.values())

def gather():
    out=[]
    for name,src in sources.items():
        try:
            rows=discover(name,src)
            print(name,len(rows),flush=True)
            out.extend(rows)
        except Exception as e:
            print(name,str(e)[:125],flush=True)
    return out

if __name__=="__main__":
    gather()

