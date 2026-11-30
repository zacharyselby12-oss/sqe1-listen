"""b395 (30 Nov 2026): tools/render_health.py tells the publisher when the render is stuck (episodes wait and 3+ runs have failed
on the newest commit) and gives one z item for Zac with the repo-fix line, never two; it closes that item once nothing waits.
Run: python3 tests/test_render_health.py (no network: the failed runs come from a file). Prints ALL PASSED."""
import json, subprocess, sys, tempfile, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import render_health as rh  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

fails = 0
def ok(c, name):
    global fails
    print(("  ok  " if c else "  FAIL ") + name)
    fails += 0 if c else 1

NOW = datetime(2026, 11, 30, 12, 40, tzinfo=timezone.utc)
HEAD = "c0ac8d1dd366338ddbebf339428273b6e1522cf8"
idx = {"episodes": [
    {"id": "land-ws05-rev-v1", "status": "queued"}, {"id": "land-ws06-rev-v1", "status": "queued"},
    {"id": "old", "status": "published"},
    {"id": "later", "status": "rendered", "notBefore": "2026-12-02T08:00:00Z"}]}
runs = [{"created_at": "2026-11-28T21:44:22Z", "html_url": "https://github.com/x/y/actions/runs/1"},
        {"created_at": "2026-11-30T12:11:39Z", "html_url": "https://github.com/x/y/actions/runs/9"},
        {"created_at": "2026-11-29T03:10:46Z", "html_url": "https://github.com/x/y/actions/runs/5"}]
tasks = [{"id": "z217", "status": "todo"}, {"id": "z9", "status": "done"}, {"id": "b395", "status": "doing"}]

r = rh.check(idx, HEAD, runs, tasks, NOW)
ok(r["stuck"] and r["waiting"] == ["land-ws05-rev-v1", "land-ws06-rev-v1"], "stuck: two queued, three failures (a rendered one not yet due doesn't wait)")
ok(r["since"] == "2026-11-28T21:44:22Z" and r["latestRun"].endswith("/runs/9") and r["fails"] == 3, "since the first failure; the newest run's link")
it = r["item"]
ok(it and it["id"] == "z218" and it["owner"] == "zac" and it["status"] == "todo" and it["stuckRender"] == "c0ac8d1", "a new z item, the next free number")
ok("sqe1-listen with push access" in it["prompt"] and "mark tracker item z218 done" in it["prompt"] and it["prompt"].startswith("Repo fix · Mon 30 Nov ·"),
   "its line adds the repo, names the item and starts with the role and the day")
ok("Sat 28 Nov 21:44" in it["title"] and "2 episodes wait on it" in it["due"] and "land-ws05-rev-v1, land-ws06-rev-v1" in it["note"], "title, due and note in plain words")
ok(r["close"] == [], "nothing to close while episodes wait")
ok(r["message"] == "Podcast audio is stuck: 3 renders have failed since Sat 28 Nov 21:44. Your tracker has the line to paste into a new chat (z218).",
   "the one message to send Zac")

r2 = rh.check(idx, HEAD, runs[:2], tasks, NOW)
ok(not r2["stuck"] and r2["item"] is None, "two failures: not stuck yet")
r3 = rh.check({"episodes": [{"id": "a", "status": "published"}]}, HEAD, runs, tasks, NOW)
ok(not r3["stuck"] and r3["item"] is None, "nothing waits: not stuck, whatever the runs say")
open_item = dict(it, status="todo")
r4 = rh.check(idx, HEAD, runs, tasks + [open_item], NOW)
ok(r4["stuck"] and r4["item"] is None and r4["message"] is None and r4["open"] == ["z218"], "already flagged: no second item, no second message")
r5 = rh.check({"episodes": [{"id": "land-ws05-rev-v1", "status": "published"}]}, "f" * 40, [], tasks + [open_item], NOW)
ok(r5["close"] == ["z218"] and not r5["stuck"], "once nothing waits, the open item is to be closed")
r6 = rh.check(idx, HEAD, runs, tasks, NOW, error="gh api: HTTP 403")
ok(not r6["stuck"] and r6["item"] is None and r6["error"], "GitHub can't be asked: no alarm, the error said")
r7 = rh.check(idx, HEAD, runs, [], NOW)
ok(r7["stuck"] and r7["item"] is None and r7["message"] is None and "no z item" in (r7["error"] or ""), "no z item read: no item (it would reuse an id), the error said")
ok("one more try about a day after the last failure" in it["note"] and "once nothing waits any more" in it["note"], "the note's wording (r76 S1, S4)")
due = {"episodes": [{"id": "d", "status": "rendered", "notBefore": "2026-11-30T08:00:00Z"}]}
ok(rh.check(due, HEAD, runs, tasks, NOW)["waiting"] == ["d"], "a rendered one now due waits, as in render.yml's check job")

# the command: tasks saved by ArtifactData (plain data, or {id, data}), the item also written to --out
with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    (d / "repo" / "episodes").mkdir(parents=True)
    (d / "repo" / "episodes" / "index.json").write_text(json.dumps(idx), encoding="utf-8")
    (d / "tr" / "tasks").mkdir(parents=True)
    (d / "tr" / "tasks" / "z217.json").write_text(json.dumps({"id": "z217", "status": "todo"}), encoding="utf-8")
    (d / "tr" / "tasks" / "z220.json").write_text(json.dumps({"id": "z220", "data": {"status": "todo", "owner": "zac"}, "version": 1}), encoding="utf-8")
    (d / "runs.json").write_text(json.dumps(runs), encoding="utf-8")
    out = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "render_health.py"), "--tasks", str(d / "tr"), "--out", str(d / "out"),
                          "--now", "2026-11-30T12:40:00Z", "--failed-runs", str(d / "runs.json"), "--head", HEAD],
                         cwd=d / "repo", capture_output=True, text=True)
    res = json.loads(out.stdout or "{}")
    ok(out.returncode == 0 and res.get("item", {}).get("id") == "z221", "the command: the next number after z220 (a wrapped document read too)")
    saved = d / "out" / "tasks" / "z221.json"
    ok(saved.exists() and json.loads(saved.read_text(encoding="utf-8")) == res["item"], "the item written to <out>/tasks/<id>.json")

print("\nALL PASSED" if not fails else "\n%d FAILED" % fails)
sys.exit(1 if fails else 0)
