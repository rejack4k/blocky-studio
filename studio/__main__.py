"""python -m studio  plan | render ID | register | publish | verify | demo"""
import argparse, datetime as dt, json, os, random, sys, time
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from . import config, hosting, ledger, notify, publisher, story as writer, trends
from .config import ROOT, WORK

def target_date(cfg, now=None):
    """The audience-local day whose FIRST slot is still at least an hour away.
    The main run happens at night UTC, which can still be 'yesterday' for the audience."""
    local = (now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo(cfg["audience_timezone"]))
    h, m = map(int, cfg["slots"][0].split(":"))
    first = local.replace(hour=h, minute=m, second=0, microsecond=0)
    return local.date() if first - local >= dt.timedelta(hours=1) else local.date() + dt.timedelta(days=1)

def due_utc(cfg, date, i):
    h, m = map(int, cfg["slots"][i].split(":"))
    local = dt.datetime(date.year, date.month, date.day, h, m, tzinfo=ZoneInfo(cfg["audience_timezone"]))
    return local.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def history(data):
    return [{"title": v["story"]["title"], "logline": v["story"]["logline"]} for _, v in sorted(data["videos"].items())]

def cmd_plan(cfg, args):
    data, date = ledger.load(), target_date(cfg)
    hist, todo = history(data), []
    seen = []
    if cfg.get("trends", {}).get("enabled"):
        try:
            seen = trends.popular(cfg)
        except Exception as e:     # trends are a bonus; never lose a day over them
            print(f"trend lookup failed, using normal rotation: {type(e).__name__}: {e}")
    themes = trends.pick(cfg, date, seen)
    print(f"{len(seen)} popular videos checked; themes: {themes}")
    avoid = [{"title": title, "logline": ""} for title, _ in seen]
    for i in (0, 1):
        vid = f"{date.isoformat()}-{i + 1}"
        if vid in data["videos"]:
            continue
        try:
            s = writer.generate(cfg, hist, themes[i], avoid)
        except writer.StoryError as e:
            notify.send(f"Story writer failed for {vid}: {e}")
            continue
        hist.append(s)
        (WORK / "stories").mkdir(parents=True, exist_ok=True)
        (WORK / "stories" / f"{vid}.json").write_text(json.dumps(s, indent=1))
        todo.append(vid)
    print("to render:", todo)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"ids={json.dumps(todo)}\ndate={date.isoformat()}\n")

def cmd_render(cfg, args):
    from .produce import produce
    path = WORK / "stories" / f"{args.id}.json"
    s = json.loads(path.read_text())
    for attempt in range(3):
        try:
            out = WORK / "out" / args.id
            report = produce(s, out, cfg)
            (out / "story.json").write_text(json.dumps(s))
            print(report)
            return
        except Exception as e:
            print(f"attempt {attempt + 1} failed: {type(e).__name__}: {e}", file=sys.stderr)
            if attempt == 2:
                notify.send(f"Render failed 3 times for {args.id}; nothing will be published. {e}")
                raise
            try:  # a fresh story fixes most failures (length, odd content)
                s = writer.generate(cfg, history(ledger.load()) + [s], s["category"])
            except writer.StoryError as we:
                print("rewrite failed:", we)

def cmd_register(cfg, args):
    """Quality-checked renders -> permanent storage + ledger entries."""
    data = ledger.load()
    for folder in sorted((WORK / "out").glob("*")):
        vid = folder.name
        if vid in data["videos"] or not (folder / "report.json").exists():
            continue
        report = json.loads((folder / "report.json").read_text())
        s = json.loads((folder / "story.json").read_text())
        hosting.store(vid, folder)
        date = dt.date.fromisoformat(vid[:10])
        data["videos"][vid] = {
            "created": dt.datetime.now(dt.timezone.utc).isoformat() + vid[-1], "due": due_utc(cfg, date, int(vid[-1]) - 1),
            "sha256": report["sha256"], "duration": report["duration"], "video_url": hosting.public_url(vid), "story": s,
            "platforms": {p: {"status": "pending", "attempts": 0} for p in cfg["platforms"]}}
        ledger.save(data, f"registered {vid}")
    hosting.build_site(data["videos"], ROOT / "_site")
    hosting.prune(data["videos"])

def wait_for_urls(data):
    for vid in sorted(data["videos"])[-4:]:
        e = data["videos"][vid]
        if not any(s["status"] in ("pending", "failed") for s in e["platforms"].values()):
            continue
        for _ in range(20):
            try:
                if requests.head(e["video_url"], timeout=30).status_code == 200:
                    break
            except requests.RequestException:
                pass
            time.sleep(15)

def cmd_publish(cfg, args):
    data = ledger.load()
    wait_for_urls(data)
    publisher.publish_all(cfg, data, hosting.fetch)
    date = os.environ.get("PLAN_DATE") or target_date(cfg).isoformat()
    missing = [i for i in (1, 2) if f"{date}-{i}" not in data["videos"]]
    if missing:
        notify.send(f"Warning: video(s) {missing} for {date} were not produced. Check the Actions log.")

def cmd_verify(cfg, args):
    data = ledger.load()
    publisher.verify_all(cfg, data)
    if cfg["made_for_kids"] is not None:
        publisher.publish_all(cfg, data, hosting.fetch)   # retries 'failed' only

def cmd_demo(cfg, args):
    """Render the bundled sample locally. Publishes nothing and needs no accounts."""
    from .produce import produce
    s = writer.validate(json.loads((ROOT / "samples" / "sample_story.json").read_text()))
    print(produce(s, WORK / "demo", cfg))
    print("Open", WORK / "demo" / "video.mp4")

def main():
    p = argparse.ArgumentParser(prog="studio")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "register", "publish", "verify", "demo"):
        sub.add_parser(name)
    sub.add_parser("render").add_argument("id")
    args = p.parse_args()
    cfg = config.load()
    globals()[f"cmd_{args.cmd}"](cfg, args)

if __name__ == "__main__":
    main()
