"""Accept only nearby addresses with five weekday return journeys."""
from transit import LIMIT, distance, walking, mapped_walk

# Transit anchors for small districts when an employer does not publish coordinates.
# Includes a conservative additional allowance for reaching a branch from its area.
AREAS={
    "70173":("Schlossplatz",35),"70174":("Stadtmitte",40),"70176":("Feuersee",45),
    "70178":("Feuersee",40),"70180":("Marienplatz",40),"70182":("Charlottenplatz",40),
    "70184":("Charlottenplatz",50),"70186":("Ostendplatz",45),"70188":("Ostendplatz",45),
    "70190":("Stöckach",45),"70191":("Milchhof",45),"70192":("Killesberg",40),
    "70193":("Schwabstraße",45),"70195":("Schwabstraße",55),"70197":("Schwabstraße",45),
    "70199":("Marienplatz",50),"70327":("Wangen Marktplatz",45),"70329":("Obertürkheim",50),
    "70372":("Bad Cannstatt",40),"70374":("Bad Cannstatt",55),"70376":("Bottroper Straße",50),
    "70378":("Neugereut",50),"70435":("Zuffenhausen",45),"70437":("Freiberg",50),
    "70439":("Stammheim",45),"70469":("Feuerbach",45),"70499":("Weilimdorf Löwen-Markt",50),
    "70563":("Vaihingen",45),"70569":("Universität",45),"70565":("Dürrlewang",50),"70567":("Möhringen Bf",45),
    "70629":("Flughafen/Messe",35),"70619":("Sillenbuch",45),"70597":("Degerloch",45),"70599":("Birkach West",40),
    "70736":("Fellbach",55),"70734":("Fellbach",55),"70806":("Kornwestheim",55),
    "70825":("Korntal",60),"71032":("Böblingen",60),"71034":("Böblingen",60),
    "71634":("Ludwigsburg",55),"71638":("Ludwigsburg",55),
    "73728":("Esslingen (N)",45),"73734":("Esslingen (N)",60),
    "73730":("Esslingen (N)",60),"73732":("Esslingen (N)",60),"73733":("Esslingen (N)",60),
    "71636":("Ludwigsburg",60),"71640":("Ludwigsburg",60),"71679":("Asperg",55),
    "71229":("Leonberg",55),"71254":("Ditzingen",55),"70839":("Gerlingen",55),
    "71332":("Waiblingen",55),"71334":("Waiblingen",60),"71394":("Rommelshausen",55),
    "71384":("Endersbach",60),"71686":("Neckargröningen Remseck",60),
    "70771":("Leinfelden",55),"73760":("Nellingen Ostfildern",60),"73207":("Plochingen",50),
}
OUTSIDE={
    "70736":"Fellbach","70734":"Fellbach","70806":"Kornwestheim","70825":"Korntal-Münchingen",
    "71032":"Böblingen","71034":"Böblingen","71634":"Ludwigsburg","71638":"Ludwigsburg",
    "73728":"Esslingen","73734":"Esslingen","73730":"Esslingen","73732":"Esslingen","73733":"Esslingen",
    "71636":"Ludwigsburg","71640":"Ludwigsburg","71679":"Asperg","71229":"Leonberg","71254":"Ditzingen",
    "70839":"Gerlingen","71332":"Waiblingen","71334":"Waiblingen","71394":"Kernen","71384":"Weinstadt",
    "71686":"Remseck","70771":"Leinfelden-Echterdingen","73760":"Ostfildern","73207":"Plochingen"
}
BRANCHES={
    ("70173","Mailänder Platz 7"):("Budapester Platz",12),
    ("70173","Königstraße 38"):("Schlossplatz",15),
    ("70192","Am Kochenhof 10"):("Killesberg",18),
    ("70376","Bottroper Straße 18"):("Bottroper Straße",20),
    ("70565","Galileistraße 7"):("Dürrlewang",25),
    ("70435","Schwieberdinger Straße 62"):("Zuffenhausen",30),
    ("70469","Stuttgarter Straße 9"):("Wilhelm-Geiger-Platz",25),
    ("70437","Adalbert-Stifter-Straße 103"):("Freiberg",30),
    ("70569","Pfaffenwaldring 5c"):("Universität",20),
}

def estimate(job,table):
    origin=table['origin']
    stops=table['stops']
    best=None
    def offer(station,out,back,routes,allowance,precision):
        nonlocal best
        maximum=max(out,back)+allowance
        if maximum>LIMIT or (best and best["minutes"]<=maximum):
            return
        best=dict(minutes=maximum,station=station,out=out+allowance,back=back+allowance,
                  allowance=allowance,accuracy=precision,routes=routes)
    if job.get("lat") is not None or job.get("lon") is not None:
        try:
            point=float(job["lat"]),float(job["lon"])
        except (ValueError,TypeError,KeyError):
            return None
        if not distance(origin,point)<=26000:
            return None
        metres=table.get("walks",{}).get(",".join(map(str,point)))
        if metres:
            offer("Home",0,0,[[],[]],mapped_walk(metres),"Walk")
        for name,coords,out,back,lines,reverse in stops.values():
            if distance(coords[0],point)>1000:
                continue
            metres=max(distance(p,point) for p in coords)
            if metres<=1000:
                offer(name,out,back,[lines,reverse],walking(metres),"Coordinates")
    else:
        pc=job.get("postcode","")
        # The Bundesagentur adds a region, as in "Ludwigsburg, Württemberg".
        town=job.get("city","").split(",")[0].strip().casefold()
        expected=OUTSIDE.get(pc,"Stuttgart").casefold()
        if pc not in AREAS or not (town==expected or town.startswith((expected+" ",expected+"-"))):
            return None
        if (pc,job.get("street"))==("70173","Mailänder Platz 7") and table.get("milaneo"):
            offer("Home",0,0,[[],[]],mapped_walk(table["milaneo"]),"Walk")
        branch=BRANCHES.get((pc,job.get("street","")))
        if job.get("manual"):
            branch=(job["anchor"],job["buffer"])
        anchor,allowance=branch or AREAS[pc]
        for name,_,out,back,lines,reverse in stops.values():
            if name==anchor:
                offer(name,out,back,[lines,reverse],allowance,"Branch area" if branch else "Postcode")
    return best


