"""Local VVS GTFS connection scan. No routing or address requests."""
import csv
import io
import math
import zipfile
from collections import defaultdict
from datetime import date,timedelta
from pathlib import Path
from boards import ROOT,CACHE,read,save

HOME_FILE=ROOT/"origin.local.json"
LIMIT=120
START=8*3600
HOME=20*3600
ARCHIVE=ROOT/"vvs.zip"

def distance(a,b):
    return math.hypot((a[0]-b[0])*111200,(a[1]-b[1])*73500)

def walking(m):
    # Estimate street distance as 1.5 times direct distance, at 4 km/h, plus a buffer.
    return math.ceil(m*1.5/66.6)+3

def mapped_walk(m):
    # Already routed over footways, so only add time for crossings and access.
    return math.ceil(m/66.6)+3

def clock(s):
    return int(s[:-6])*3600+int(s[-5:-3])*60+int(s[-2:])

def holidays(year):
    """Public holidays in Baden-Württemberg. They run a Sunday timetable."""
    a,b,c=year%19,year//100,year%100
    h=(19*a+b-b//4-(b-(b+8)//25+1)//3+15)%30
    k=(32+2*(b%4)+2*(c//4)-h-c%4)%7
    m=(a+11*h+22*k)//451
    n=h+k-7*m+114
    easter=date(year,n//31,n%31+1)
    fixed=[(1,1),(1,6),(5,1),(10,3),(11,1),(12,25),(12,26)]
    return {date(year,*d) for d in fixed}|{easter+timedelta(days=d) for d in (-2,1,39,50,60)}

def dates(now):
    days=(now+timedelta(days=i) for i in range(1,20))
    return [d.strftime("%Y%m%d") for d in days if d.weekday()<5 and d not in holidays(d.year)][:5]

def scan(edges,mask,initial,transfers):
    ready=dict(initial)
    arrival={s:(v,()) for s,v in initial.items()}
    on={}
    path={s:() for s in initial}
    for start,end,a,b,trip,line,active,pickup,drop in edges:
        if not active & mask:
            continue
        if trip not in on:
            if not pickup or start<ready.get(a,99999):
                continue
            on[trip]=path[a]+(line,)
        if not drop or end>=arrival.get(b,(99999,))[0]:
            continue
        lines=on[trip]
        arrival[b]=(end,lines)
        for other,seconds in transfers[b]:
            when=end+seconds
            if when<ready.get(other,99999):
                ready[other]=when
                path[other]=lines
    return arrival

def build(now,home):
    days=dates(now)
    z=zipfile.ZipFile(ARCHIVE)
    def rows(name,header=True):
        stream=io.TextIOWrapper(z.open(name+".txt"),encoding="utf-8-sig",newline="")
        return csv.DictReader(stream) if header else csv.reader(stream)
    info=next(rows("feed_info"))
    if days[0]<info['feed_start_date'] or days[-1]>info["feed_end_date"]:
        raise RuntimeError("VVS timetable out of date. Replace vvs.zip with the current official VVS feed.")
    stops={r["stop_id"]:(float(r["stop_lat"]),float(r["stop_lon"]),r["stop_name"]) for r in rows("stops")}
    origin=home["origin"]
    near={i:s for i,s in stops.items() if distance(origin,s)<=30000}
    initial={i:mapped_walk(m)*60 for i,m in home['platform_metres'].items() if i in near}
    if not initial:
        raise RuntimeError("No mapped home platforms in this VVS feed. Recheck the local access walks.")
    fwd=defaultdict(list)
    rev=defaultdict(list)
    for i in near:
        fwd[i].append((i,180))
        rev[i].append((i,180))
    for r in rows("transfers"):
        a,b=r["from_stop_id"],r["to_stop_id"]
        if a in near and b in near and a!=b and r["transfer_type"]!="3":
            length=max(180,int(r["min_transfer_time"] or 0),math.ceil(distance(near[a],near[b])/1.0))
            fwd[a].append((b,length))
            rev[b].append((a,length))
    weekday=['monday','tuesday','wednesday','thursday','friday']
    calendar=defaultdict(int)
    for r in rows("calendar"):
        for k,day in enumerate(days):
            if r["start_date"]<=day<=r["end_date"] and r[weekday[date.fromisoformat(day).weekday()]]=="1":
                calendar[r["service_id"]]|=1<<k
    for r in rows("calendar_dates"):
        if r["date"] in days:
            bit=1<<days.index(r["date"])
            if r["exception_type"]=="1":
                calendar[r["service_id"]]|=bit
            else:
                calendar[r["service_id"]]&=~bit
    routes={r['route_id']:r['route_short_name'] for r in rows("routes")}
    trips={r["trip_id"]:(routes[r["route_id"]],calendar[r["service_id"]])
           for r in rows("trips") if calendar[r["service_id"]]}
    outgoing=[]
    incoming=[]
    raw=rows('stop_times',False)
    next(raw)
    prev=None
    for row in raw:
        trip=row[0]
        if trip not in trips or row[3] not in near or not row[1] or not row[2]:
            prev=None
            continue
        if prev and trip==prev[0]:
            dep=prev[2]
            if '08:'<=dep<'10:' or '18:'<=dep<'20:':
                a,b=prev[3],row[3]
                line,active=trips[trip]
                departure,arrival=clock(dep),clock(row[1])
                if START<=departure<=arrival<=START+7200:
                    outgoing.append((departure-START,arrival-START,a,b,trip,line,active,prev[6] in ('','0'),row[7] in ('','0')))
                if HOME-7200<=departure<=arrival<=HOME:
                    incoming.append((HOME-arrival,HOME-departure,b,a,trip,line,active,row[7] in ('','0'),prev[6] in ('','0')))
        prev=row
    z.close()
    outgoing.sort()
    incoming.sort()
    result=[]
    for k in range(len(days)):
        am=scan(outgoing,1<<k,initial,fwd)
        pm=scan(incoming,1<<k,initial,rev)
        by_stop=defaultdict(lambda:[[],[]])
        for j,times in enumerate([am,pm]):
            for key,(seconds,lines) in times.items():
                if not lines:continue
                place=":".join(key.split(":")[:3])
                by_stop[place][j].append([seconds, key, list(lines if j==0 else reversed(lines))])
        result.append({key:[min(a),min(b)] for key,(a,b) in by_stop.items() if a and b})
    table={}
    for key in set.intersection(*(set(day) for day in result)):
        trips=[day[key] for day in result]
        # Keep the slowest example in each direction.
        out=max(v[0] for v in trips)
        back=max(v[1] for v in trips)
        coords=[near[leg[1]][:2] for pair in trips for leg in pair]
        table[key]=[near[out[1]][2],coords,math.ceil(out[0]/60),math.ceil(back[0]/60),out[2],back[2]]
    return {"days":days,"stops":table,"version":info["feed_version"]}

def timetable():
    now=date.today()
    cache=CACHE/'times.json'
    home=read(HOME_FILE,{})
    if not home.get("origin") or not home.get("platform_metres"):
        raise RuntimeError("Missing private origin.local.json. No substitute departure stop used.")
    data=read(cache,{})
    if data.get('days')!=dates(now) or any(path.stat().st_mtime>cache.stat().st_mtime for path in (ARCHIVE,HOME_FILE,Path(__file__))):
        data=build(now,home)
        save(cache,data)
    return dict(data,origin=[*home['origin'],'home'],walks=home.get('store_metres',{}),milaneo=home.get('milaneo_metres'))

if __name__=="__main__":
    data=timetable()
    print(data['days'],len(data['stops']))
    print([(v[0],v[2:]) for k,v in data['stops'].items() if k.startswith('de:08111:') and v[0] in ('Stadtmitte','Wilhelma','Feuerbach','Bad Cannstatt','Schlossplatz')])

