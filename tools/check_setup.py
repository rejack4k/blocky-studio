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

def gemini():
    errors = []
    for model in cfg["story"]["models"]:     # same fallback order as the daily run
        try:
            story.call_gemini(model, 'Return JSON {"ok": true}')
            return model
        except story.StoryError as e:
            errors.append(str(e)[:200])
    raise story.StoryError(" | ".join(errors))

def channels():
    found = buffer.channels()
    missing = [p for p in cfg["platforms"] if p not in found and not (p == "youtube" and os.environ.get("YT_REFRESH_TOKEN"))]
    assert not missing, f"connect these in Buffer: {missing}"
    return list(found)

check("config made_for_kids", kids)
check("Gemini API key", gemini)
if "youtube" in cfg["platforms"] and os.environ.get("YT_REFRESH_TOKEN"):
    check("YouTube token", lambda: youtube.token() and None)
check("Buffer channels", channels)
notify.send("Studio setup test message. If you can read this, notifications work.")
sys.exit(1 if bad else 0)
