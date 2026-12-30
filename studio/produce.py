"""story.json -> finished, quality-checked video + thumbnail."""
import hashlib, json, shutil, time, zlib
from . import animate, edit, subtitles, thumbnail, voice

def produce(story, workdir, cfg):
    workdir.mkdir(parents=True, exist_ok=True)
    v = cfg["video"]
    seed = zlib.crc32(story["title"].encode())
    t0 = time.time()
    tl = voice.build(story, workdir, v["fps"], seed, style=cfg.get("voice_style", "normal"))
    if not v["min_seconds"] - 0.5 <= tl["duration"] <= v["max_seconds"] - 0.5:
        raise edit.QAError(f"voiceover is {tl['duration']:.1f}s; story must be rewritten")
    (workdir / "timeline.json").write_text(json.dumps(tl))
    subtitles.write(tl, workdir / "subs.ass")
    shutil.rmtree(workdir / "frames", ignore_errors=True)
    animate.render_video(story, tl, workdir / "frames", v, seed)
    if len(list((workdir / "frames").glob("*.jpg"))) != tl["frames"]:
        raise edit.QAError("some frames did not render")
    edit.encode(workdir, v["fps"])
    report = edit.quality_gate(workdir / "video.mp4", tl["duration"], v["min_seconds"], v["max_seconds"])
    animate.render_thumbnail(story, workdir / "thumb_raw.jpg", v, seed)
    thumbnail.add_title(workdir / "thumb_raw.jpg", story["thumbnail"]["text"], workdir / "thumb.jpg")
    report["sha256"] = hashlib.sha256((workdir / "video.mp4").read_bytes()).hexdigest()
    report["render_minutes"] = round((time.time() - t0) / 60, 1)
    shutil.rmtree(workdir / "frames")
    (workdir / "report.json").write_text(json.dumps(report))
    return report
