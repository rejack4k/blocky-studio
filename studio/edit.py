"""Final edit with FFmpeg, then the quality gate that blocks broken videos."""
import json, re, subprocess

def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if p.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {p.stderr[-800:]}")
    return p

def encode(workdir, fps):
    run(["ffmpeg", "-y", "-framerate", str(fps), "-i", "frames/f%05d.jpg", "-i", "mix.wav",
         "-vf", "scale=1080:1920:flags=lanczos,subtitles=subs.ass,fps=30,format=yuv420p",
         "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
         "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "6M", "-bufsize", "12M",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "160k", "-shortest",
         "-movflags", "+faststart", "video.mp4"], cwd=workdir)

class QAError(Exception):
    pass

def quality_gate(video, expected_seconds, min_s, max_s):
    problems = []
    info = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)]).stdout)
    streams = {s["codec_type"]: s for s in info["streams"]}
    dur = float(info["format"]["duration"])
    v = streams.get("video")
    if not v or "audio" not in streams:
        raise QAError("missing video or audio stream")
    if (v["width"], v["height"], v["codec_name"]) != (1080, 1920, "h264"):
        problems.append(f"wrong format {v['width']}x{v['height']} {v['codec_name']}")
    if not min_s <= dur <= max_s:
        problems.append(f"duration {dur:.1f}s outside {min_s}-{max_s}")
    if abs(dur - expected_seconds) > 1.0:
        problems.append(f"duration {dur:.1f}s differs from timeline {expected_seconds:.1f}s")
    size = int(info["format"]["size"])
    if not 1_000_000 < size < 95_000_000:
        problems.append(f"suspicious file size {size}")
    log = run(["ffmpeg", "-v", "info", "-xerror", "-i", str(video), "-vf",
               "blackdetect=d=1:pix_th=0.08,freezedetect=n=0.001:d=4", "-af", "volumedetect", "-f", "null", "-"]).stderr
    if "black_start" in log:
        problems.append("black section detected")
    if "freeze_start" in log:
        problems.append("frozen picture detected")
    m = re.search(r"mean_volume: (-?[\d.]+) dB", log)
    if not m or float(m.group(1)) < -35:
        problems.append("audio silent or far too quiet")
    if problems:
        raise QAError("; ".join(problems))
    return {"duration": round(dur, 1), "bytes": size}
