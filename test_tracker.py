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


