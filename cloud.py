"""GitHub Actions entry point. The local dashboard and personal address stay on the PC."""
import base64
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
import zlib
import csv
import io
import zipfile
from datetime import date
from pathlib import Path

from boards import CACHE, read, save
from tracker import digest, local_rows, selected
from transit import ARCHIVE, build

# Only a public city reference point for pruning distant stops. Route calculations
# use a public station and a fixed 25-minute allowance in both directions.
CITY = (48.784, 9.182)
STATE_PATH = "watch.enc"
NTFY = "https://ntfy.sh/"
CONTEXT = b"minijobwatcher-cloud-v1"


def seal(data, key):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = secrets.token_bytes(12)
    payload = json.dumps(data, separators=(",", ":"), sort_keys=True).encode()
    return nonce + AESGCM(key).encrypt(nonce, zlib.compress(payload), CONTEXT)


def unseal(raw, key):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    payload = AESGCM(key).decrypt(raw[:12], raw[12:], CONTEXT)
    state = json.loads(zlib.decompress(payload))
    if state.get("version") != 1 or not isinstance(state.get("seen"), list):
        raise ValueError("Unexpected state format. Refusing to reset alert history.")
    return state


def state_api(data=None):
    repo = os.environ["GITHUB_REPOSITORY"]
    endpoint = "https://api.github.com/repos/" + repo + "/contents/" + STATE_PATH
    headers = {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
               "Accept": "application/vnd.github+json", "User-Agent": "MiniJobwatcher"}
    if data is None:
        req = urllib.request.Request(endpoint + "?ref=state", headers=headers)
    else:
        headers["Content-Type"] = "application/json"
        req = urllib.request.Request(endpoint, headers=headers, method="PUT",
                                     data=json.dumps(data).encode())
    with urllib.request.urlopen(req, timeout=40) as response:
        return json.load(response)


def publish(title, message, click=None):
    topic = os.environ["MINI_NTFY_TOPIC"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]{32,64}", topic):
        raise ValueError("Check MINI_NTFY_TOPIC in Actions secrets")
    data = {"topic": topic, "title": title[:120], "message": message}
    if click:
        data["click"] = click
    req = urllib.request.Request(NTFY, data=json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            result = json.load(response)
        return (result.get("event") == "message" and result.get("topic") == topic
                and bool(result.get("id")))
    except urllib.error.HTTPError as exc:
        print("ntfy refused the request, HTTP", exc.code)
    except (OSError, ValueError):
        print("ntfy delivery could not be confirmed.")
    return False


def deliver(jobs, seen, sender):
    pending = {digest(j["url"]): j for j in jobs if digest(j["url"]) not in seen}
    count = 0
    while pending:
        keys = list(pending)
        if len(keys) <= 5:
            batch = keys[:1]
            j = pending[batch[0]]
            ok = sender(j["kind"] + " · " + j.get("employer", j["source"]),
                        j["title"][:240] + "\n" + j["postcode"] + " " + j["city"],
                        j["url"])
        else:
            lines, batch = [], []
            for key, j in pending.items():
                line = f'{j["source"]} · {j["title"][:95]} · {j["postcode"]}\n{j["url"]}'
                if len(("\n\n".join(lines + [line])).encode()) > 3600:
                    break
                lines.append(line)
                batch.append(key)
            if not batch:
                raise ValueError("Unexpectedly large application link")
            ok = sender(f"Stuttgart · {len(batch)} new options", "\n\n".join(lines))
        if not ok:
            return count, False
        for key in batch:
            seen.add(key)
            del pending[key]
        count += len(batch)
    return count, True


def routes():
    if not ARCHIVE.is_file():
        raise RuntimeError("Missing public VVS GTFS archive.")
    with zipfile.ZipFile(ARCHIVE) as archive:
        rows = csv.DictReader(io.TextIOWrapper(archive.open("stops.txt"), encoding="utf-8-sig"))
        # mapped_walk(1450) gives 25 minutes including its fixed allowance. The route scan only
        # changes platforms after a ride, so the S-Bahn level needs its own entry: 28 minutes,
        # which adds the three-minute transfer. Without it no S-Bahn town is reachable.
        walks = {"Hauptbahnhof (A.-Klett-Platz)": 1450, "Stuttgart Hauptbahnhof (tief)": 1650}
        names = {r["stop_id"]: r["stop_name"] for r in rows}
        access = {i: walks[name] for i, name in names.items() if name in walks}
    if {names[i] for i in access} != set(walks):
        raise ValueError("Stuttgart central station missing from public VVS data")
    data = build(date.today(), {"platform_metres": access, "origin": CITY})
    return dict(data, origin=[*CITY, "Stuttgart"])


def snapshot(seen):
    # Keep only remote board data. The last request timestamp does not need a
    # commit on every identical run, but refusal and Retry-After pauses do.
    cache = {}
    for path in CACHE.glob("*.json"):
        if path.name == "times.json" or path.name.startswith("candidates-"):
            continue
        data = read(path, {})
        if isinstance(data, dict) and ("robots" in data or path.name.startswith("lane-")):
            data.pop("last", None)
        cache[path.name] = data
    return {"version": 1, "seen": sorted(seen), "cache": cache}


def retry_once(action, wait=10):
    """GitHub's API sometimes answers a single request with a 5xx or a timeout."""
    try:
        return action()
    except (urllib.error.URLError, OSError, ValueError) as exc:
        print("State request failed once, retrying:", type(exc).__name__)
        time.sleep(wait)
        return action()


def save_state(data, saved, old, key):
    body = {"branch": "state", "message": "Save encrypted watch state",
            "content": base64.b64encode(seal(data, key)).decode()}
    try:
        state_api(dict(body, sha=saved["sha"]))
    except (urllib.error.URLError, OSError) as exc:
        print("Saving state failed once, retrying:", type(exc).__name__)
        time.sleep(10)
        current = state_api()
        # Overwrite only the history this run started from; never someone else's newer save.
        if current["sha"] != saved["sha"] and unseal(base64.b64decode(current["content"]), key) != old:
            raise RuntimeError("State changed during the run. Not overwriting it.") from exc
        state_api(dict(body, sha=current["sha"]))


def warning(note):
    return any(s in note for s in ("unavailable", "stopped:", "saved only", "platform paused"))


def summary_line(note):
    """Only fixed labels and counts go to public Actions logs, never error text."""
    source = re.split(" · | [|] | listing unavailable", note)[0]
    pending = re.search(r"(\d+) pending", note)
    if "desktop only" in note:
        return f"{source} — desktop only, no answer to GitHub's servers"
    if not warning(note):
        status = "checked"
    elif "paused" in note:
        status = "paused after a refusal or error"
    elif "stopped:" in note:
        status = "stopped early, error or refusal"
    else:
        status = "check failed"
    if pending:
        count = int(pending[1])
        if count == 0 and not warning(note):
            status += ", queue clear"
        else:
            status += f", {count} pending"
    return f"{source} — {status}"


def check():
    key = bytes.fromhex(os.environ["MINI_STATE_KEY"])
    saved = retry_once(state_api)
    old = unseal(base64.b64decode(saved["content"]), key)
    if any(CACHE.glob("*.json")):
        raise ValueError("Run the cloud check only in a clean GitHub workspace.")
    for name, data in old["cache"].items():
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\.json", name):
            raise ValueError("Unexpected cache entry")
        save(CACHE / name, data)
    # A manual check can immediately follow a scheduled one.
    time.sleep(10)
    table = routes()
    seen = set(old["seen"])
    before = len(seen)
    delivered = True

    def send(items):
        nonlocal delivered
        with lock:
            if delivered:
                _, delivered = deliver(selected(items, table), seen, publish)

    import threading
    lock = threading.Lock()
    notes, outcome = [], "ok"
    try:
        candidates, notes = local_rows(False, send)
        # Stored manual links stay in the dashboard. They have no live availability signal.
        jobs = selected([j for j in candidates if not j.get("manual")], table)
        send(jobs)
        warnings = [n for n in notes if warning(n)]
        report = [f"### {len(jobs)} local matches · {len(seen)-before} newly delivered",
                  f"{len(warnings)} source warnings · {len(notes)} sources", ""]
        report += ["- " + summary_line(note) for note in notes]
        print("\n".join(report))
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text("\n".join(report), encoding="utf-8")
        if not delivered:
            raise RuntimeError("Unconfirmed job alerts will be retried on the next check.")
        if len(warnings) == len(notes):
            raise RuntimeError("All sources failed or are paused.")
    except BaseException as exc:
        outcome = (type(exc).__name__ + ": " + str(exc))[:300]
        raise
    finally:
        changed = snapshot(seen)
        # The run's outcome and full source notes stay inside the encrypted state for diagnosis.
        changed["last_run"] = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "outcome": outcome, "notes": notes}
        if changed != old:
            save_state(changed, saved, old, key)


if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("Use Refresh.cmd for local checks.")
    if sys.argv[1:] == ["test"]:
        if not publish("Mini Jobwatcher", "Test successful · Stuttgart job alerts are connected."):
            sys.exit("Test could not be confirmed")
        print("ntfy accepted the test message.")
    elif sys.argv[1:] == ["check"]:
        check()
    else:
        sys.exit("Choose test or check.")

