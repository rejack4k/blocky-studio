"""Free storage: GitHub Releases keeps each video; GitHub Pages serves recent ones at public URLs
(Buffer downloads videos from a URL). Uses the `gh` CLI that every GitHub runner has."""
import os, shutil, subprocess
from pathlib import Path
from .config import ROOT, WORK

def gh(*args, check=True):
    p = subprocess.run(["gh", *args], capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"gh {args[0]} {args[1]}: {p.stderr[-300:]}")
    return p

def public_url(vid):
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    return f"https://{owner.lower()}.github.io/{repo}/{vid}.mp4"

def store(vid, folder: Path):
    files = [str(folder / n) for n in ("video.mp4", "thumb.jpg")]
    if gh("release", "view", f"v-{vid}", check=False).returncode == 0:
        gh("release", "upload", f"v-{vid}", *files, "--clobber")
    else:
        gh("release", "create", f"v-{vid}", *files, "--title", vid, "--notes", "Rendered episode")

def fetch(vid):
    d = WORK / "fetched" / vid
    d.mkdir(parents=True, exist_ok=True)
    if not (d / "video.mp4").exists():
        gh("release", "download", f"v-{vid}", "--dir", str(d), "--clobber")
    return d / "video.mp4", d / "thumb.jpg"

def build_site(video_ids, site: Path, keep=8):
    shutil.rmtree(site, ignore_errors=True)
    site.mkdir(parents=True)
    shutil.copytree(ROOT / "site", site, dirs_exist_ok=True)     # home page + privacy policy
    for vid in sorted(video_ids)[-keep:]:
        try:
            shutil.copy(fetch(vid)[0], site / f"{vid}.mp4")
        except RuntimeError as e:
            print("skipping", vid, e)

def prune(video_ids, keep=30):
    for vid in sorted(video_ids)[:-keep]:
        gh("release", "delete", f"v-{vid}", "--yes", "--cleanup-tag", check=False)
