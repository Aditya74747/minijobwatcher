import unittest
from unittest.mock import patch
import json
import re
from tracker import baseline,digest,local_rows,render,selected,ROOT
from area import estimate
from transit import timetable

class LocalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table=timetable()
        with patch("urllib.request.urlopen",side_effect=AssertionError("Network use")):
            rows,cls.notes=local_rows(True)
        cls.jobs=selected(rows,cls.table)

    def test_no_out_of_area_guesses(self):
        for row in [dict(city="Berlin",postcode="70173"),dict(city="Stuttgart",postcode="99999"),
                    dict(lat=52.52,lon=13.405),dict(city="Stuttgart"),{}]:
            self.assertIsNone(estimate(row,self.table))

    def test_return_and_maximum(self):
        t=dict(origin=(48.79,9.19),stops={"id":["Schlossplatz",[],40,86,[],[]]})
        j=dict(postcode="70173",city="Stuttgart")
        self.assertIsNone(estimate(j,t))
        t["stops"]["id"][3]=85
        self.assertEqual(estimate(j,t)["minutes"],120)

    def test_first_run_and_unread_backlog(self):
        state=set()
        self.assertEqual(baseline(state,[dict(url="a")]),{digest("a")})
        self.assertEqual(baseline(state,[dict(url="a"),dict(url="b")]),{digest("b")})
        self.assertFalse(baseline(state,[]))
        self.assertFalse(baseline(state,[dict(url="a")]))

    def test_no_age_limit_but_drop_expired_and_unlocated(self):
        row=dict(title="Minijob",source="test",kind="Minijob",city="Stuttgart",
                 postcode="70173",url="https://test.example/a",posted="2020-01-01")
        items=selected([row,dict(row,expires="2020-06-01",url="https://test.example/b"),
                        dict(row,postcode="",url="https://test.example/c")],self.table)
        self.assertEqual([j["url"] for j in items],[row["url"]])

    def test_only_local_part_time(self):
        from extras import personio,parse_page,softgarden
        item="<position><office>{}</office><schedule>{}</schedule><name>Raumpflege</name><id>52</id></position>"
        xml="<root>"+item.format("Berlin","part-time")+item.format("Stuttgart","full-time")+item.format("Stuttgart","part-time")+"</root>"
        self.assertEqual(len(list(personio("inboundBUZZ",xml))),1)
        self.assertEqual(list(parse_page("Fun Sport Events","<h3>Initiativbewerbung</h3>Minijob")),[])
        page='<div class="matchElement" id="job_id_42"><a href="/job/42/Minijob-Milaneo">Minijob Milaneo</a><span class="location-view-item">Stuttgart</span></div>'
        self.assertEqual(len(list(softgarden("ONLY & SONS",page))),1)
        self.assertFalse(list(softgarden("ONLY & SONS",page.replace("Stuttgart","Berlin"))))

    def test_studyheads_named_workplaces_only(self):
        import boards
        base="https://studyheads.de/jobs/"
        urls=[base+"stud-aushilfe-m-w-d-an-der-frischtheke-in-stuttgart/1893ea6f",
              base+"studentenjob-in-stuttgart-und-umgebung-stuttgart/85a88be4",
              base+"stud-aushilfe-m-w-d-kommissionieren-in-berlin/dda8101f",
              "https://studyheads.de/standorte/stuttgart"]
        xml="".join(f"<url><loc>{u}</loc></url>" for u in urls)
        with patch.object(boards,"get",return_value=xml),patch.object(boards,"save"):
            rows=boards.page_links("Studyheads",boards.sources["Studyheads"])
        self.assertEqual([r["url"] for r in rows],urls[:1])
        from listings import parse
        page={"@type":"JobPosting","title":"Stud. Aushilfe (m/w/d) an der Frischtheke in Stuttgart",
              "employmentType":["PART_TIME"],"hiringOrganization":{"name":"Studyheads"},
              "jobLocation":{"address":{"addressLocality":"Stuttgart","postalCode":"70188"}}}
        item=parse(rows[0],'<script type="application/ld+json">'+json.dumps(page)+'</script>')
        self.assertEqual((item["postcode"],item["kind"],item["employer"]),("70188","Aushilfe","Studyheads"))
        page["jobLocation"]["address"]={"addressLocality":"","postalCode":""}
        self.assertIsNone(parse(rows[0],'<script type="application/ld+json">'+json.dumps(page)+'</script>'))

    def test_agency_direct_employers_with_one_workplace(self):
        from agency import to_job
        def item(title="Mitarbeiter im Verkauf (m/w/d) Minijob",firma="Primark Mode Ltd. & Co. KG",
                 street="Königstr.",plz="70173",minijob=True,places=1):
            loc={"adresse":{"plz":plz,"ort":"Stuttgart","strasse":street},"breite":48.7757,"laenge":9.1763}
            return {"stellenangebotsTitel":title,"firma":firma,"referenznummer":"10001-1-S",
                    "istGeringfuegigeBeschaeftigung":minijob,"stellenlokationen":[loc]*places,
                    "datumErsteVeroeffentlichung":"2026-12-16"}
        job=to_job(item())
        self.assertEqual((job["kind"],job["postcode"],job["lat"]),("Minijob","70173",48.7757))
        self.assertEqual(job["url"],"https://www.arbeitsagentur.de/jobsuche/jobdetail/10001-1-S")
        self.assertNotIn("lat",to_job(item(street=None)))          # postcode centre only
        self.assertIsNone(to_job(item(places=2)))                   # several workplaces
        self.assertIsNone(to_job(item(plz="10115")))                # outside the region
        self.assertIsNone(to_job(item(firma="Lidl Vertriebs-GmbH")))  # read from its own board
        self.assertIsNone(to_job(item(firma="Kruschina GmbH Gebäudereinigung")))
        self.assertIsNone(to_job(item(title="Fahrer (m/w/d) Minijob")))
        self.assertIsNone(to_job(item(title="Filialleiter (m/w/d)")))
        self.assertIsNone(to_job(item(title="Buchhalter Teilzeit",minijob=False)))
        self.assertEqual(to_job(item(title="Aushilfe Service (m/w/d)",minijob=False))["kind"],"Aushilfe")
        # Odd jobs only: professional roles are dropped, café, shop and cleaning work stays.
        for title in ["Sachbearbeitung (m/w/d)","MFA (w/m/d) auf Minijob-Basis","Webentwickler TYPO3 (m/w/d)","Accounting Specialist (m/w/d)",
                      "ZMP für Prophylaxe - MiniJob","Quereinsteiger (m/w/d) in der Finanzberatung"]:
            self.assertIsNone(to_job(item(title=title)),title)
        for title in ["Büroreinigung Minijob","Spüler (m/w/d) auf Minijob-Basis","Warenverräumung / Regalpflege Minijob",
                      "Verkaufsberater (m/w/d) als Aushilfe","Barista Minijob 15 € Stundenlohn"]:
            self.assertIsNotNone(to_job(item(title=title)),title)

    def test_agency_part_time_from_api_fields(self):
        from agency import to_job
        def item(title,part=True):
            return {"stellenangebotsTitel":title,"firma":"NewPolitan","referenznummer":"1","arbeitszeitTeilzeitAbend":part,
                    "arbeitszeitVollzeit":True,"stellenlokationen":[{"adresse":{"plz":"70173","ort":"Stuttgart"}}]}
        self.assertEqual(to_job(item("Küchenhilfe (m/w/d)"))["kind"],"Teilzeit")
        self.assertEqual(to_job(item("Servicekraft gesucht!"))["kind"],"Teilzeit")
        self.assertIsNone(to_job(item("Küchenhilfe (m/w/d)",part=False)))
        for title in ("Koch (m/w/d) in Teilzeit","Verkäufer mit Filialverantwortung (m/w/d)","Mitarbeiter Kundenservice","Servicekraft in Vollzeit"):
            self.assertIsNone(to_job(item(title)),title)

    def test_agency_one_job_under_two_numbers_alerts_once(self):
        from agency import unique
        a=dict(employer="TEDi GmbH",title="Aushilfe",postcode="70597",street="",url="https://www.arbeitsagentur.de/jobsuche/jobdetail/2")
        b=dict(a,url="https://www.arbeitsagentur.de/jobsuche/jobdetail/1")
        c=dict(a,postcode="70563",url="https://www.arbeitsagentur.de/jobsuche/jobdetail/3")
        self.assertEqual([j["url"][-1] for j in unique([a,b,c])],["1","3"])
        self.assertEqual(unique([b,a,c]),unique([a,b,c]))

    def test_losteria_feed_part_time_with_address(self):
        from extras import sg_feed
        def entry(pc,types,title="Barkeeper (m/w/d)",places=1):
            place={"@type":"Place","address":{"postalCode":pc,"addressLocality":"Stuttgart","streetAddress":"Kronprinzstraße 11"}}
            return {"item":{"title":title,"url":"https://losteria.career.softgarden.de/jobs/1/x/","employmentType":types,
                            "jobLocation":[place]*places if places>1 else place}}
        feed=json.dumps({"dataFeedElement":[entry("70173",["PART_TIME"]),entry("80331",["PART_TIME"]),
                                            entry("70173",["FULL_TIME"]),entry("70173",["PART_TIME"],places=2),
                                            entry("70173",["PART_TIME"],title="Assistant Manager (m/w/d)")]})
        rows=list(sg_feed("L'Osteria",feed))
        self.assertEqual([(r["postcode"],r["street"],r["kind"]) for r in rows],[("70173","Kronprinzstraße 11","Teilzeit")])
        with self.assertRaises(ValueError):
            list(sg_feed("L'Osteria","{}"))

    def test_marche_odd_jobs_with_venue_coordinates(self):
        from extras import marche
        def item(i,title,sub="",geo=(9.2055,48.8045)):
            return {"Id":i,"Title":title,"SubTitle":sub,"Location":"Stuttgart Wilhelma","UrlEncodedTitle":"x",
                    "GeoLocation":{"type":"Point","coordinates":list(geo)} if geo else None}
        jobs=[item(1,"Kioskverkäufer (m/w/d)","in Teilzeit, Saison März bis Oktober"),
              item(2,"Koch (m/w/d)","in Teilzeit"),item(3,"Servicekraft (m/w/d)","in Teilzeit",geo=None),
              item(4,"Studentische Aushilfe Service (m/w/d)")]
        page='window.jobMap = new JobMap(\n L.map("job-map"),\n '+json.dumps(jobs)+', {});'
        rows=list(marche("Marché",page))
        self.assertEqual([(r["title"],r["kind"],r["lat"]) for r in rows],
                         [("Kioskverkäufer (m/w/d)","Teilzeit",48.8045),("Studentische Aushilfe Service (m/w/d)","Student",48.8045)])
        self.assertEqual(rows[0]["url"],"https://jobs.marche-international.com/Job/1/x")
        with self.assertRaises(ValueError):
            list(marche("Marché","<html></html>"))

    def test_nordsee_needs_a_named_location(self):
        from extras import nordsee
        def entry(title,summary):
            return (f'<entry><title>{title}</title><link href="https://karriere.nordsee.com/de/x-de-j1.html"/>'
                    f'<summary type="html">{summary}</summary></entry>')
        feed=('<feed xmlns="http://www.w3.org/2005/Atom">'
              +entry("Aushilfe Verkauf Restaurant (m/w/d) 8 Std./Woche","in Stuttgart Standort: Königstraße 1, 70173 StuttgartArbeitszeit: 8 Std./Woche")
              +entry("Mitarbeiter Verkauf (m/w/d) in Teilzeit","in Stuttgart")
              +entry("Schichtleiter Restaurant (m/w/d)","Standort: Königstraße 1, 70173 Stuttgart Arbeitszeit: 30 Std.")
              +entry("Mitarbeiter Verkauf (m/w/d) in Teilzeit","Standort: Leopoldstraße 82, 80802 München Arbeitszeit")
              +'</feed>')
        rows=list(nordsee("NORDSEE",feed))
        self.assertEqual([(r["street"],r["postcode"],r["city"],r["kind"]) for r in rows],
                         [("Königstraße 1","70173","Stuttgart","Aushilfe")])

    def test_join_single_office_part_time_only(self):
        from extras import join_page
        def page(jobs,offices=1):
            office={"streetName":"Schloßplatz","streetNumber":"2","postalCode":"70173","cityName":"Stuttgart"}
            data={"pageData":{"company":{"domain":"isopi","offices":[office]*offices},
                              "jobs":{"items":jobs}}}
            return '<script type="application/json" id="island-page-data">'+json.dumps(data)+'</script>'
        def item(title,kind):
            return {"idParam":"1-x","title":title,"employmentType":{"name":kind},"city":{"cityName":"Stuttgart"}}
        jobs=[item("Barista (m/w/d)","Employee"),item("Servicekraft (m/w/d)","Mini-job"),item("Service Teilzeit","Employee")]
        rows=list(join_page("ISOPI",page(jobs)))
        self.assertEqual([(r["kind"],r["street"],r["url"]) for r in rows],
                         [("Minijob","Schloßplatz 2","https://join.com/companies/isopi/1-x"),
                          ("Teilzeit","Schloßplatz 2","https://join.com/companies/isopi/1-x")])
        self.assertEqual(list(join_page("ISOPI",page(jobs,offices=2))),[])
        with self.assertRaises(ValueError):
            list(join_page("ISOPI","<html></html>"))

    def test_kiko_gerber_branch(self):
        from extras import softgarden
        row='<div class="matchElement" id="job_id_{0}"><a href="/job/{0}/x">{1}</a><span class="location-view-item">Stuttgart</span></div>'
        page=row.format(1,"Sales Assistant (m/w/d) Teilzeit Stuttgart Gerber")
        rows=list(softgarden("KIKO Milano",page))
        self.assertEqual([(r["street"],r["postcode"],r["kind"]) for r in rows],[("Sophienstraße 21","70178","Teilzeit")])

    def test_missing_robots_means_no_rules(self):
        import boards, urllib.error, tempfile, pathlib
        from polite_http import FetchError
        def fake(url,timeout=22):
            if url.endswith("/robots.txt"):
                try:
                    raise urllib.error.HTTPError(url,301,"Moved",{},None)
                except urllib.error.HTTPError as e:
                    raise FetchError("redirect") from e
            return "<feed/>"
        with tempfile.TemporaryDirectory(dir=ROOT/"cache") as d, \
             patch.object(boards,"CACHE",pathlib.Path(d)), patch.object(boards.http,"get_text",side_effect=fake), \
             patch.object(boards.time,"sleep"), patch.dict(boards.__dict__,{"allowed_hosts":{"karriere.nordsee.com"}}):
            self.assertEqual(boards.get("https://karriere.nordsee.com/de/feed"),"<feed/>")

    def test_recruitee_one_local_location(self):
        from extras import recruitee
        def offer(code,locations,title="Servicekraft (m/w/d) Minijob"):
            return {"title":title,"status":"published","employment_type_code":code,"remote":False,
                    "careers_url":"https://x.recruitee.com/o/a","locations":locations,"published_at":"2026-12-07 10:00:00 UTC"}
        stuttgart={"country_code":"DE","postal_code":"70173","street":"Karlstraße 3","city":"Stuttgart"}
        austria={"country_code":"AT","postal_code":"7111","street":"x","city":"Parndorf"}
        feed=json.dumps({"offers":[offer("parttime_minijob",[stuttgart]),offer("fulltime_permanent",[stuttgart],"Koch"),
                                   offer("parttime_minijob",[austria]),offer("parttime_minijob",[stuttgart,stuttgart])]})
        rows=list(recruitee("60 Seconds to Napoli",feed))
        self.assertEqual([(r["street"],r["postcode"],r["kind"]) for r in rows],[("Karlstraße 3","70173","Minijob")])

    def test_teamtailor_feed_address(self):
        from extras import teamtailor
        item=('<item><title>Restaurantmitarbeiter :in</title><link>https://jobs.fiveguys.de/jobs/1-a</link>'
              '<description>Voll-, Teilzeit oder Aushilfe</description><tt:locations><tt:location><tt:address>{}</tt:address>'
              '<tt:zip>{}</tt:zip><tt:city>{}</tt:city></tt:location></tt:locations></item>')
        feed=('<rss xmlns:tt="https://teamtailor.com/locations"><channel>'+item.format("Königstraße 1","70173","Stuttgart")
              +item.format("Potsdamer Platz 11","10785","Berlin")+'</channel></rss>')
        rows=list(teamtailor("Five Guys",feed))
        self.assertEqual([(r["street"],r["postcode"],r["city"],r["kind"]) for r in rows],[("Königstraße 1","70173","Stuttgart","Aushilfe")])

    def test_rsg_list_rows(self):
        from extras import rsg_list
        row=('<div class="joboffer_container"><a target="_self" href="https://jobs.rsggroup.com/Servicekraft-Minijob-wmd-de-j8074.html">'
             'Servicekraft Minijob (w/m/d)</a>\n<div id="job_teaser">McFIT Stuttgart-Feuerbach GmbH</div>\n</div>'
             '<div class="joboffer_informations joboffer_box">\n<i class="fa fa-map-marker fa-fw" aria-hidden="true"></i>Stuttgart\n</div>')
        self.assertEqual(rsg_list(row),[("https://jobs.rsggroup.com/Servicekraft-Minijob-wmd-de-j8074.html",
                                         "Servicekraft Minijob (w/m/d)","McFIT Stuttgart-Feuerbach GmbH","Stuttgart")])
        with self.assertRaises(ValueError):
            rsg_list("<html></html>")

    def test_softgarden_nearby_towns(self):
        from extras import job_details
        def details(town,pc):
            data={"@type":"JobPosting","employmentType":"PART_TIME",
                  "jobLocation":{"address":{"addressLocality":town,"postalCode":pc,"streetAddress":"Tilsiter Straße 15"}}}
            return job_details('<script type="application/ld+json">'+json.dumps(data)+'</script>',"Aushilfe Verkauf Minijob")
        self.assertEqual(details("Sindelfingen","71065"),("Tilsiter Straße 15","71065","Minijob","","Sindelfingen"))
        self.assertIsNone(details("Berlin","71065"))
        self.assertIsNone(details("Sindelfingen","10115"))

    def test_apetito_canteens_with_contract_codes(self):
        from extras import apetito
        def vac(title,codes,loc):
            return {"schedule":{c:True for c in codes},"location":{loc:True},
                    "listItemMarkup":f'<a href="/stellenangebot/x-{loc}"></a><h3>{title}</h3>'}
        data={"location":{"1":{"name":"Doris-Leibinger-Schule","zip":"71254","city":"Ditzingen","latitude":48.82,"longitude":9.06},
                          "2":{"name":"Dresden","zip":"01108","city":"Dresden","latitude":51.1,"longitude":13.7}},
              "vacancy":{"a":vac("Küchenkraft Schulmensa",["8"],"1"),"b":vac("Koch (m/w/d)",["2"],"1"),
                         "c":vac("Küchenkraft",["1"],"1"),"d":vac("Küchenkraft",["2"],"2")}}
        rows=list(apetito("apetito catering",json.dumps(data)))
        self.assertEqual([(r["title"],r["kind"],r["postcode"],r["lat"]) for r in rows],[("Küchenkraft Schulmensa","Minijob","71254",48.82)])

    def test_decathlon_sitemap_slugs(self):
        from extras import decathlon
        base="https://joinus.decathlon-karriere.de/de/annonce/"
        sm="<urlset>"+"".join(f"<url><loc>{base}{s}</loc></url>" for s in
             ["3731753-verkaufer-mwx-minijob-71634-ludwigsburg","4201617-fachberater-fahrrader-71634-ludwigsburg",
              "1-teamleiter-mwx-teilzeit-70173-stuttgart","2-verkaufer-mwx-teilzeit-10115-berlin"])+"</urlset>"
        rows=list(decathlon("Decathlon",sm))
        self.assertEqual([(r["postcode"],r["city"],r["kind"],r["title"]) for r in rows],
                         [("71634","Ludwigsburg","Minijob","Verkäufer (m/w/x) minijob")])

    def test_rossmann_index_and_links(self):
        import boards
        index='<sitemapindex><sitemap><loc>https://jobs.rossmann.de/sitemap.xml?sitemap=vacancies&amp;cHash=abc</loc></sitemap></sitemapindex>'
        urls=["https://jobs.rossmann.de/stellenanzeige/verkaeufer-m-w-d-teilzeit-am-standort-stuttgart-1-177397.html",
              "https://jobs.rossmann.de/stellenanzeige/ausbildung-zum-kaufmann-am-standort-stuttgart-2-1.html",
              "https://jobs.rossmann.de/stellenanzeige/verkaeufer-m-w-d-teilzeit-am-standort-berlin-3-2.html"]
        sitemap="<urlset>"+"".join(f"<url><loc>{u}</loc></url>" for u in urls)+"</urlset>"
        def fake(u):
            return sitemap if "sitemap=vacancies&cHash=abc" in u else index
        with patch.object(boards,"get",side_effect=fake),patch.object(boards,"save"):
            rows=boards.page_links("Rossmann",boards.sources["Rossmann"])
        self.assertEqual([r["url"] for r in rows],urls[:1])

    def test_wlb_student_postings_only(self):
        from extras import parse_page
        link='<li><a href="/fileadmin/Inhalte/PDFs/6_%C3%9Cber_uns/Stellenangebote/{0}.pdf" class="link-download">{1}</a></li>'
        page=("<ul>"+link.format("a","studentische Aushilfskräfte (m/w/d) für Empfang und Information")
              +link.format("b","eine Verwaltungssachbearbeitung (m/w/d) in Teilzeit (40 %)")
              +link.format("c","Hilfskräfte (m/w/d) für die Verpackung")+"</ul>")
        rows=list(parse_page("WLB",page))
        self.assertEqual([(r["kind"],r["postcode"]) for r in rows],[("Student","70173"),("Aushilfe","70173")])
        self.assertTrue(rows[0]["url"].startswith("https://www.wlb-stuttgart.de/fileadmin/"))

    def test_sostrene_and_bauhaus(self):
        from extras import sostrene, bauhaus
        from urllib.parse import quote
        vac=('{{\\"title\\":\\"{0}\\",\\"titleAsUrl\\":\\"a\\",\\"talentPool\\":false,\\"deadline\\":\\"2026-12-31T22:59:00Z\\",'
             '\\"department\\":\\"x\\",\\"location\\":\\"{1}\\",\\"shortId\\":\\"n5kocc\\"}}')
        page=vac.format("Aushilfe Verkauf Ludwigsburg (m/w/d)","Wilhelmstr. 26, 71638, Ludwigsburg, Germany")+vac.format(
            "Aushilfe Verkauf","Multergasse 22, 9000, St. Gallen, Switzerland")
        rows=list(sostrene("Søstrene Grene",page))
        self.assertEqual([(r["street"],r["postcode"],r["city"],r["expires"]) for r in rows],
                         [("Wilhelmstr. 26","71638","Ludwigsburg","2026-12-31")])
        base="https://bewerben.bauhaus.info/job/"
        sm="<urlset>"+"".join(f"<url><loc>{base}{quote(s)}/1/</loc></url>" for s in
             ["Stuttgart-Möhringen-Werkstudent-Studentische-Aushilfe-(mwd)-70565","Stuttgart-Möhringen-Praktikant-(mwd)-70565"])+"</urlset>"
        self.assertEqual([(r["postcode"],r["kind"]) for r in bauhaus("Bauhaus",sm)],[("70565","Student")])

    def test_action_newest_sales_jobs_and_trailing_json(self):
        import extras
        from listings import posting
        self.assertEqual(posting('<script type="application/ld+json">{"@type":"JobPosting","title":"x"},</script>')["title"],"x")
        sm=("<urlset><url><loc>https://de.action.jobs/stellenangebote/verkaufer-mwd-e1</loc><lastmod>2026-11-01</lastmod></url>"
            "<url><loc>https://de.action.jobs/stellenangebote/filialleiter-mwd-e2</loc><lastmod>2026-12-01</lastmod></url>"
            "<url><loc>https://de.action.jobs/stellenangebote/minijob-verkauf-mwd-e3</loc><lastmod>2026-12-10</lastmod></url></urlset>")
        with patch.object(extras,"cached_details",side_effect=lambda n,h,c,limit=3: iter([(c,limit)])):
            (candidates,limit),=extras.action("Action",sm)
        self.assertEqual([u[-2:] for u,_ in candidates],["e3","e1"])
        self.assertEqual(limit,6)

    def test_stuvus_paid_jobs_without_contact_details(self):
        from extras import parse_page
        page=('<h3>Ausschreibungen für bezahlte Stellen bei stuvus</h3><ul><li>Mitarbeiter*in im frei[raum] Café (Minijob), '
              'Bewerbung an kontakt@example.org</li><li><a href="/x/kopier.pdf">Studentische Hilfskraft kopier[lädle]</a></li></ul></div>')
        rows=list(parse_page("stuvus",page))
        self.assertEqual([(r["title"],r["kind"],r["postcode"]) for r in rows],
                         [("Mitarbeiter*in im frei[raum] Café (Minijob)","Minijob","70569"),
                          ("Studentische Hilfskraft kopier[lädle]","Student","70569")])
        self.assertTrue(all("@" not in r["title"] for r in rows))
        none='<h3>Ausschreibungen für bezahlte Stellen bei stuvus</h3> <p>derzeit keine.</p> </div>'
        self.assertEqual(list(parse_page("stuvus",none)),[])

    def test_sample_days_skip_public_holidays(self):
        from transit import dates,holidays
        from datetime import date
        self.assertEqual(dates(date(2026,12,23)),["20261224","20261228","20261229","20261230","20261231"])
        self.assertEqual(dates(date(2026,12,30))[:3],["20261231","20270104","20270105"])
        self.assertTrue({date(2027,3,26),date(2027,3,29),date(2027,5,6),date(2027,5,17),date(2027,5,27)}<=holidays(2027))

    def test_town_with_region_and_new_postcodes(self):
        table=dict(origin=(48.784,9.182),stops={"x":["Ludwigsburg",[],50,53,[],[]]})
        self.assertEqual(estimate(dict(postcode="71638",city="Ludwigsburg, Württemberg"),table)["minutes"],108)
        self.assertEqual(estimate(dict(postcode="71636",city="Ludwigsburg"),table)["minutes"],113)
        self.assertIsNone(estimate(dict(postcode="71638",city="Berlin, Ludwigsburg"),table))

    def test_thomas_sabo_store_only(self):
        from extras import personio
        item="<position><office>{}</office><schedule>part-time</schedule><name>Stuttgart | Sales Associate (m/w/d)</name><id>7</id></position>"
        xml="<root>"+item.format("Shop Stuttgart, Marktplatz")+item.format("Shop Berlin, KaDeWe")+"</root>"
        rows=list(personio("THOMAS SABO",xml))
        self.assertEqual([(r["street"],r["postcode"],r["kind"]) for r in rows],[("Marktplatz 12","70173","Teilzeit")])

    def test_new_softgarden_addresses(self):
        from extras import job_details
        def details(city,contract):
            metadata={"@type":"JobPosting","employmentType":contract,
                      "jobLocation":{"address":{"addressLocality":city,"postalCode":"70178"}}}
            return job_details('<script type="application/ld+json">'+json.dumps(metadata)+'</script>',"Service")
        self.assertEqual(details("Stuttgart","PART_TIME")[2],"Teilzeit")
        self.assertIsNone(details("Berlin","PART_TIME"))
        self.assertIsNone(details("Stuttgart","FULL_TIME"))

    def test_stable_hosted_id(self):
        url="https://example.softgarden.io/job/112/Minijob"
        self.assertEqual(digest(url+"?jobDbPVId=123"),digest(url+"?jobDbPVId=124"))
        self.assertNotEqual(digest("https://example.org/#East"),digest("https://example.org/#West"))

    def test_live_refresh_publishes_without_waiting(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import tracker
        with TemporaryDirectory(dir=ROOT/"cache") as work:
            out=Path(work)/"dashboard.html"
            state=Path(work)/"seen.json"
            sample=self.jobs[:2]
            def simulated(offline,notify=None):
                if offline:
                    return sample[:1],[]
                notify(sample[:1])
                self.assertTrue(out.exists())
                self.assertIn(digest(sample[0]["url"]),out.read_text(encoding="utf-8"))
                return sample,[]
            with patch.object(tracker,"OUTPUT",out),patch.object(tracker,"STATE",state),patch.object(tracker,"local_rows",simulated):
                tracker.run()
                self.assertEqual(len(json.loads(state.read_text())["recent"]),2)
                tracker.run()
                self.assertFalse(json.loads(state.read_text())["recent"])

    def test_local_snapshot(self):
        self.assertEqual(self.table["origin"][2],"home")
        private=json.loads((ROOT/"origin.local.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(self.table["origin"][:2],private["origin"])
        self.assertNotIn("origin",json.loads((ROOT/"cache"/"times.json").read_text("utf-8")))
        self.assertEqual(len(self.table["days"]),5)
        self.assertGreater(len(self.jobs),0)
        self.assertEqual(len(self.jobs),len({j["url"] for j in self.jobs}))
        for j in self.jobs:
            self.assertTrue(j['url'].startswith("https://"))
            self.assertTrue(0<j['route']['minutes']<=120)
            self.assertLessEqual(max(j["route"]["out"],j["route"]["back"]),120)

    def test_direct_walk_from_home(self):
        table=dict(origin=(48.79,9.19),stops={},walks={"48.791,9.191":730})
        job=dict(lat=48.791,lon=9.191)
        result=estimate(job,table)
        self.assertEqual(result["accuracy"],"Walk")
        self.assertEqual(result["minutes"],14)
        self.assertIsNone(estimate(dict(lat=48.7901,lon=9.191),table))

    def test_render(self):
        result=render(self.jobs,self.notes,self.table,set())
        data=json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',result,re.S)[1])
        self.assertEqual(len(data),len(self.jobs))
        self.assertFalse(any(x["new"] for x in data))
        self.assertNotIn('{{JOBS}}',result)
        self.assertTrue(all("origin=" not in item["map"] for item in data))
        for coordinate in self.table["origin"][:2]:
            self.assertNotIn(str(coordinate),result)
        self.assertTrue(all(x["map"].startswith("https://www.google.com/maps/") for x in data))

if __name__=="__main__":
    unittest.main()


