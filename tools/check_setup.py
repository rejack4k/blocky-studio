"""Tests every key and connection without posting anything. Run from the 'Check setup' workflow."""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import config, notify, story
from studio.publish import buffer, youtube

cfg, bad = config.load(), []
def check(name, fn):
    try:
        print("OK  ", name, fn() or "")
    except Exception as e:
        print("FAIL", name, "-", e); bad.append(name)

def kids():
    assert cfg["made_for_kids"] is not None, "set made_for_kids in config.yaml"

def gemini():     # writes one real story, with the same retries and backup models as the daily run
    st = story.generate(cfg, [], "school story")
    words = sum(len(line["text"].split()) for sc in st["scenes"] for line in sc["lines"])
    return f"wrote '{st['title']}' ({words} words)"

def key_shapes():   # says only whether each value looks right, never prints it
    cid, sec, ref = (os.environ.get(n, "").strip() for n in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    wrong = []
    if not cid.endswith(".apps.googleusercontent.com"):
        wrong.append("YT_CLIENT_ID should end with .apps.googleusercontent.com")
    if not sec.startswith("GOCSPX-"):
        wrong.append("YT_CLIENT_SECRET should start with GOCSPX-")
    if not ref.startswith("1//"):
        wrong.append("YT_REFRESH_TOKEN should start with 1//")
    assert not wrong, "; ".join(wrong)
    return "all three look right"

def channels():
    found = buffer.channels()
    missing = [p for p in cfg["platforms"] if p not in found and not (p == "youtube" and os.environ.get("YT_REFRESH_TOKEN"))]
    assert not missing, f"connect these in Buffer: {missing}"
    return list(found)

check("config made_for_kids", kids)
check("Story writer", gemini)
if "youtube" in cfg["platforms"] and os.environ.get("YT_REFRESH_TOKEN"):
    check("YouTube key format", key_shapes)
    check("YouTube token", lambda: youtube.token() and None)
check("Buffer channels", channels)
notify.send("Studio setup test message. If you can read this, notifications work.")
sys.exit(1 if bad else 0)
