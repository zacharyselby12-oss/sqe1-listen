#!/usr/bin/env python3
"""Is the podcast render stuck? For the publisher (the kit's PUBLISHER.md step 2a; b395, Mon 30 Nov 2026).

    python3 tools/render_health.py --tasks <dir> [--out <dir>] [--now ISO] [--failed-runs <file>]

Run it from the clone's root, after `git pull`. <dir>: the tracker's `tasks` read into it with ArtifactData (any depth),
as the kit's `progress.py halt-task` reads them.

Stuck = episodes wait (queued, or rendered and due) AND 3 or more "Render and publish" runs have failed on the newest
commit. render.yml's check job then stops the scheduled retries (one try once the newest failure is 20 hours old), so
nothing changes until someone fixes it, and only a chat Zac starts can be given this repository (a scheduled session can't).

Prints one line of JSON:
  {"stuck": bool, "head": sha7, "fails": n, "since": ISO|null, "latestRun": url|null, "waiting": [ids],
   "open": [ids], "item": {...}|null, "message": text|null, "close": [ids], "error": text|null}
  open   the tracker's stuck-render items (`stuckRender` set) that aren't done;
  item   a new z item for Zac, only when stuck and none is open; also written to <out>/tasks/<id>.json (set it in the
         tracker inline, without if_version, as RUNBOOK's halt-task item); "message": the one line to send Zac with it;
  close  open stuck-render items to mark done: nothing waits any more (made, or held after 3 failed renders).
If GitHub can't be asked, it says so in "error" and reports not stuck (it never raises a false alarm). If no z item was
read (an empty or failed tracker read), it says so in "error" and makes no item (it would reuse an id).
--failed-runs: a JSON list of the failed runs on the newest commit ({"created_at", "html_url"}), for tests.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ROOT = os.getcwd()
STUCK_AFTER = 3
DEFAULT_SLUG = "zacharyselby12-oss/sqe1-listen"
LONDON = ZoneInfo("Europe/London")


def parse_time(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def iso(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def london(t, with_time=True):
    t = t.astimezone(LONDON)
    day = "%s %d %s" % (t.strftime("%a"), t.day, t.strftime("%b"))
    return "%s %s" % (day, t.strftime("%H:%M")) if with_time else day


def waiting(index, now):
    """The same rule as render.yml's check job: queued, or rendered and due."""
    def due(e):
        return not e.get("notBefore") or now >= parse_time(e["notBefore"])
    return [e["id"] for e in index.get("episodes", [])
            if e.get("status") == "queued" or (e.get("status") == "rendered" and due(e))]


def repo_slug():
    try:
        url = subprocess.run(["git", "remote", "get-url", "origin"], capture_output=True, text=True, check=True).stdout
        m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?\s*$", url)
        if m:
            return m.group(1)
    except Exception:  # noqa: BLE001
        pass
    return DEFAULT_SLUG


def failed_runs_on(head):
    """The failed 'Render and publish' runs on this commit, from GitHub (gh)."""
    out = subprocess.run(
        ["gh", "api", "repos/%s/actions/workflows/render.yml/runs?head_sha=%s&status=failure&per_page=100" % (repo_slug(), head)],
        capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError("gh api: " + (out.stderr or out.stdout).strip()[:300])
    return json.loads(out.stdout).get("workflow_runs", [])


def read_tasks(tdir):
    """The tracker's tasks as saved by ArtifactData (each file the document's data, or {id, data, ...})."""
    tasks = []
    for f in glob.glob(os.path.join(tdir, "**", "*.json"), recursive=True):
        try:
            with open(f, encoding="utf-8") as fh:
                doc = json.load(fh)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(doc, dict) and isinstance(doc.get("data"), dict):
            doc = dict(doc["data"], id=doc.get("id") or doc["data"].get("id"))
        if isinstance(doc, dict):
            doc.setdefault("id", os.path.basename(f)[:-5])
            tasks.append(doc)
    return tasks


def next_z(tasks):
    """TRACKER-RULES: the owner's letter plus the next free number (never reused)."""
    nums = [int(m.group(1)) for m in (re.match(r"^z(\d+)$", str(t.get("id"))) for t in tasks) if m]
    return "z%d" % (max(nums, default=0) + 1)


def make_item(zid, head7, fails, since, latest, wait, now):
    shown = ", ".join(wait[:4]) + (" and %d more" % (len(wait) - 4) if len(wait) > 4 else "")
    day = london(now, with_time=False)
    line = ("Repo fix · %s · You're Zac's build helper for his SQE1 Study System. Through the link to my computer, read HUB.md "
            "in C:\\Users\\User\\Downloads\\Claude Code and follow it. First add the GitHub repository zacharyselby12-oss/sqe1-listen "
            "with push access (my OK for the render fix). Then find why the podcast's 'Render and publish' runs fail "
            "(gh run list --workflow render.yml, then gh run view <id> --log-failed on the newest failure), fix what is ours "
            "(a full review if render.yml changes), check that the next run makes the waiting episodes and the live feed has them, "
            "mark tracker item %s done, tell me in a few plain lines what was wrong and what you changed, log your tokens and stop."
            ) % (day, zid)
    note = ("Publisher, %s (b395's check): the podcast's 'Render and publish' runs have failed %d times on the newest commit "
            "(%s) since %s, so %d episode%s (%s) %s made. After 3 failures on one commit the scheduled retries stop (one more "
            "try about a day after the last failure), so this won't clear by itself. Latest failed run: %s. A chat you start can "
            "be given the repository; a self-started one can't. The publisher marks this done once nothing waits any more.") % (
        london(now), fails, head7, london(since) if since else "?", len(wait), "" if len(wait) == 1 else "s", shown,
        "isn't" if len(wait) == 1 else "aren't", latest or "?")
    return {"id": zid, "title": "Paste one line into a new chat so the stuck podcast renders get fixed (they've failed since %s)"
                                % (london(since) if since else "?"),
            "owner": "zac", "status": "todo", "order": 0.5,
            "due": "When you're next at your laptop, today if you can (%d episode%s wait%s on it)" % (
                len(wait), "" if len(wait) == 1 else "s", "s" if len(wait) == 1 else ""),
            "where": "A new chat in the Claude app on your laptop (it needs the link to your computer)",
            "note": note, "prompt": line, "stuckRender": head7, "createdAt": iso(now), "updatedAt": iso(now)}


def check(index, head, runs, tasks, now, error=None):
    wait = waiting(index, now)
    head7 = head[:7]
    fails = len(runs)
    times = sorted(parse_time(r["created_at"]) for r in runs if r.get("created_at"))
    since = times[0] if times else None
    latest = max(runs, key=lambda r: r.get("created_at") or "").get("html_url") if runs else None
    stuck = bool(wait) and fails >= STUCK_AFTER and not error
    open_items = [t["id"] for t in tasks if t.get("stuckRender") and t.get("status") != "done"]
    have_z = any(re.match(r"^z\d+$", str(t.get("id"))) for t in tasks)
    if stuck and not open_items and not have_z:
        error = "no z item was read from the tracker (an empty or failed read), so no item was made"
    item = make_item(next_z(tasks), head7, fails, since, latest, wait, now) if stuck and not open_items and have_z else None
    close = open_items if not wait else []
    message = ("Podcast audio is stuck: %d renders have failed since %s. Your tracker has the line to paste into a new chat (%s)."
               % (fails, london(since) if since else "?", item["id"])) if item else None
    return {"stuck": stuck, "head": head7, "fails": fails, "since": iso(since) if since else None, "latestRun": latest,
            "waiting": wait, "open": open_items, "item": item, "message": message, "close": close, "error": error}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--out")
    ap.add_argument("--now")
    ap.add_argument("--failed-runs")
    ap.add_argument("--head")
    a = ap.parse_args(argv)
    now = parse_time(a.now) if a.now else datetime.now(timezone.utc)
    with open(os.path.join(ROOT, "episodes", "index.json"), encoding="utf-8") as f:
        index = json.load(f)
    head = a.head or subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    error = None
    try:
        if a.failed_runs:
            with open(a.failed_runs, encoding="utf-8") as f:
                runs = json.load(f)
        else:
            runs = failed_runs_on(head)
    except Exception as e:  # noqa: BLE001
        runs, error = [], str(e)[:300]
    res = check(index, head, runs, read_tasks(a.tasks), now, error)
    if res["item"] and a.out:
        os.makedirs(os.path.join(a.out, "tasks"), exist_ok=True)
        with open(os.path.join(a.out, "tasks", res["item"]["id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(res["item"], f, ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
