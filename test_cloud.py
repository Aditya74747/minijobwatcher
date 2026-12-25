import unittest
from unittest.mock import patch
from cloud import deliver, publish, seal, unseal
from tracker import digest


def job(i):
    return dict(url=f"https://example.org/jobs/{i}", kind="Minijob", title="Kasse",
                source="Test", postcode="70173", city="Stuttgart")


class CloudTests(unittest.TestCase):
    def test_failure_and_retry(self):
        seen = {digest(job(0)["url"])}
        with patch("cloud.publish", side_effect=[True, False]) as send:
            self.assertEqual(deliver([job(0), job(1), job(2)], seen, send), (1, False))
            self.assertEqual(send.call_count, 2)
        self.assertEqual(deliver([job(0), job(1), job(2)], seen, lambda *a: True), (1, True))
        self.assertEqual(deliver([job(2)], seen, self.fail), (0, True))

    def test_batch_carries_every_link(self):
        seen, sent = set(), []
        def send(title, body, click=""):
            self.assertLessEqual(len(body.encode()), 3600)
            sent.append(body + click)
            return True
        self.assertEqual(deliver([job(i) for i in range(90)], seen, send), (90, True))
        self.assertLess(len(sent), 10)
        self.assertEqual("".join(sent).count("https://example.org/jobs/"), 90)

    def test_summary_separates_paused_failed_and_clear(self):
        from cloud import summary_line
        self.assertEqual(summary_line("Lidl | 16 local candidates | 79 pending | "),
                         "Lidl — checked, 79 pending")
        self.assertEqual(summary_line("PENNY | 17 local candidates | 0 pending | "),
                         "PENNY — checked, queue clear")
        self.assertEqual(summary_line("REWE | 15 local candidates | 9 pending | stopped: HTTP Error 403: Forbidden"),
                         "REWE — stopped early, error or refusal, 9 pending")
        self.assertEqual(summary_line("Lidl listing unavailable: paused until 2026-12-18 02:00 · using saved results · 95 pending"),
                         "Lidl — paused after a refusal or error, 95 pending")
        self.assertEqual(summary_line("Weidemann · 1 saved only · timed out"), "Weidemann — check failed")
        self.assertEqual(summary_line("Kaufland | desktop only"), "Kaufland — desktop only, no answer to GitHub's servers")
        self.assertNotIn("Forbidden", summary_line("REWE | 1 local candidates | 2 pending | stopped: Forbidden"))

    def test_state_save_retries_without_overwriting_newer_history(self):
        import base64, urllib.error
        from cloud import save_state
        key = bytes(range(32))
        old = {"version": 1, "seen": ["a"], "cache": {}}
        saved = {"sha": "s1"}
        fail = urllib.error.URLError("timeout")
        def remote(data):
            return {"sha": "s2", "content": base64.b64encode(seal(data, key)).decode()}
        # Same history behind a new sha: the retry saves on top of it.
        calls = []
        def api(body=None):
            calls.append(body and body.get("sha"))
            if body is None:
                return remote(old)
            if len(calls) == 1:
                raise fail
            return {}
        with patch("cloud.state_api", side_effect=api), patch("cloud.time.sleep"):
            save_state(dict(old, seen=["a", "b"]), saved, old, key)
        self.assertEqual(calls, ["s1", None, "s2"])
        # Someone else saved newer history: refuse instead of overwriting it.
        def api2(body=None):
            if body is None:
                return remote(dict(old, seen=["a", "z"]))
            raise fail
        with patch("cloud.state_api", side_effect=api2), patch("cloud.time.sleep"):
            with self.assertRaises(RuntimeError):
                save_state(dict(old, seen=["a", "b"]), saved, old, key)

    def test_cloud_start_reaches_sbahn_towns(self):
        from cloud import routes
        best = {}
        for stop in routes()["stops"].values():
            best[stop[0]] = min(best.get(stop[0], 999), max(stop[2], stop[3]))
        for town in ("Bad Cannstatt", "Feuerbach", "Vaihingen", "Fellbach", "Ludwigsburg",
                     "Esslingen (N)", "Kornwestheim", "Leonberg", "Waiblingen"):
            self.assertLess(best.get(town, 999), 70, town)

    def test_encrypted_state(self):
        from cryptography.exceptions import InvalidTag
        key = bytes(range(32))
        data = {"version": 1, "seen": ["example"], "cache": {}}
        raw = seal(data, key)
        self.assertNotIn(b"example", raw)
        self.assertEqual(unseal(raw, key), data)
        with self.assertRaises(InvalidTag):
            unseal(raw, bytes(32))

    def test_ntfy_confirmation(self):
        topic = "A" * 40
        with patch.dict("os.environ", MINI_NTFY_TOPIC=topic), patch("cloud.urllib.request.urlopen") as post:
            response = post.return_value.__enter__.return_value
            response.read.return_value = ('{"event":"message","topic":"'+topic+'","id":"ok"}').encode()
            self.assertTrue(publish("Test", "Message"))
            response.read.return_value = b'{}'
            self.assertFalse(publish("Test", "Message"))

