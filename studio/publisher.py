"""Duplicate-safe publishing state machine.

pending -> submitting -> scheduled -> published
                   \\-> failed (definitely not posted; retried, max 3)
                   \\-> unknown (maybe posted; reconciled or left for you, never blindly retried)
"""
import datetime as dt
import os
from . import ledger, notify
from .publish import buffer, youtube
from .publish.errors import Rejected, Unknown

MAX_ATTEMPTS = 3

def _iso(x):
    return x.strftime("%Y-%m-%dT%H:%M:%SZ")

def due_time(stored_iso, now=None):
    """A slot that has passed (late run or retry) moves to 20 minutes from now."""
    now = now or dt.datetime.now(dt.timezone.utc)
    due = dt.datetime.strptime(stored_iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    return _iso(max(due, now + dt.timedelta(minutes=20)))

def submit_one(data, vid, platform, cfg, files, channels):
    entry = data["videos"][vid]
    st = entry["platforms"][platform]
    if st["status"] not in ("pending", "failed") or st["attempts"] >= MAX_ATTEMPTS:
        return
    story = entry["story"]
    due = due_time(entry["due"])
    try:
        if platform == "youtube" and os.environ.get("YT_REFRESH_TOKEN"):
            st["via"] = "youtube"
            video, thumb = files(vid)
            st.update(status="submitting", attempts=st["attempts"] + 1)
            ledger.save(data, f"{vid} {platform} submitting")     # if this fails we do not upload
            pid = youtube.upload(video, thumb, youtube.metadata(story, due, cfg["mode"], cfg["made_for_kids"]))
        else:
            if platform not in channels:
                raise Rejected(f"no {platform} channel connected in Buffer")
            st["via"] = "buffer"     # also YouTube, when no Google API keys are set
            payload = buffer.post_input(platform, channels[platform], story, entry["video_url"], due,
                                        cfg["mode"], cfg["label_ai_generated"], cfg["made_for_kids"])
            st.update(status="submitting", attempts=st["attempts"] + 1)
            ledger.save(data, f"{vid} {platform} submitting")
            pid = buffer.create(payload)
        st.update(status="scheduled", id=pid, due=due, error="")
        notify.send(f"Scheduled: {story['title']} -> {platform} at {due} ({cfg['mode']} mode)")
    except Rejected as e:
        if st["status"] != "submitting":
            st["attempts"] += 1
        st.update(status="failed", error=str(e)[:300])
        notify.send(f"FAILED {platform} for {story['title']} (attempt {st['attempts']}/{MAX_ATTEMPTS}): {st['error']}")
    except Unknown as e:
        st.update(status="unknown", error=str(e)[:300])
        notify.send(f"CHECK {platform} for '{story['title']}': outcome unknown ({e}). Not retrying, to avoid a duplicate.")
    except Exception as e:
        if st["status"] == "submitting":
            st["status"] = "unknown"
        else:
            st.update(status="failed", attempts=st["attempts"] + 1)
        st["error"] = f"{type(e).__name__}: {e}"[:300]
        notify.send(f"Problem on {platform} for '{story['title']}': {st['error']}")
    ledger.save(data, f"{vid} {platform} {st['status']}")

def is_duplicate(data, vid):
    mine = data["videos"][vid]
    return any(k != vid and v["created"] < mine["created"] and
               (v["sha256"] == mine["sha256"] or v["story"]["title"].lower() == mine["story"]["title"].lower())
               for k, v in data["videos"].items())

def publish_all(cfg, data, files):
    if cfg["made_for_kids"] is None:
        raise SystemExit("Set made_for_kids: true or false in config.yaml (required by YouTube/COPPA).")
    need_buffer = any(p != "youtube" for p in cfg["platforms"]) or not os.environ.get("YT_REFRESH_TOKEN")
    channels = {}
    if need_buffer:
        try:
            channels = buffer.channels()
        except Exception as e:
            notify.send(f"Buffer is unreachable: {e}")
    recent = sorted(data["videos"])[-6:]
    for vid in recent:
        entry = data["videos"][vid]
        if entry.get("sample") or is_duplicate(data, vid):
            continue
        for platform in entry["platforms"]:
            submit_one(data, vid, platform, cfg, files, channels)

def verify_all(cfg, data):
    """Confirm scheduled posts went live; settle 'submitting'/'unknown' leftovers."""
    for vid in sorted(data["videos"])[-10:]:
        entry = data["videos"][vid]
        for platform, st in entry["platforms"].items():
            title = entry["story"]["title"]
            try:
                if st["status"] in ("submitting", "unknown"):
                    found = None
                    if platform == "youtube" and st.get("via") != "buffer":
                        found = youtube.find_by_title(youtube.metadata(entry["story"], entry["due"], cfg["mode"], False)["snippet"]["title"])
                    if found:
                        st.update(status="scheduled", id=found, error="")
                    elif st["status"] == "submitting":
                        st.update(status="unknown", error="run stopped during upload")
                        notify.send(f"CHECK {platform} for '{title}': the run stopped mid-upload. See SETUP.md, 'Unknown status'.")
                if st["status"] == "scheduled":
                    mod = youtube if platform == "youtube" and st.get("via") != "buffer" else buffer
                    new, info = mod.status(st["id"], cfg["mode"])
                    if new == "published":
                        st.update(status="published", link=info)
                        word = "Test draft saved" if info == "Buffer draft" else "Published"
                        notify.send(f"{word}: '{title}' on {platform} {info}")
                    elif new in ("failed", "blocked"):
                        st.update(status=new, error=info)
                        notify.send(f"FAILED on {platform}: '{title}': {info}")
            except Exception as e:
                print(f"verify {vid} {platform}: {type(e).__name__}: {e}")
        ledger.save(data, f"verified {vid}")
