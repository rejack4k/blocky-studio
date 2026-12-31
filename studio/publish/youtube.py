"""Official YouTube Data API v3."""
import json, os
import requests
from .errors import Rejected, Unknown

API = "https://www.googleapis.com/youtube/v3"

def token():
    r = requests.post("https://oauth2.googleapis.com/token", timeout=60, data={
        "client_id": os.environ["YT_CLIENT_ID"].strip(), "client_secret": os.environ["YT_CLIENT_SECRET"].strip(),
        "refresh_token": os.environ["YT_REFRESH_TOKEN"].strip(), "grant_type": "refresh_token"})
    if r.status_code != 200:
        raise Rejected(f"YouTube login failed ({r.json().get('error')}). Re-run tools/youtube_auth.py")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}

def metadata(story, due_iso, mode, made_for_kids):
    cap = story["captions"]
    tags = [t.lstrip("#")[:30] for t in cap.get("tags", [])][:12]
    desc = (f"{cap['youtube_description']}\n\n{' '.join(cap.get('hashtags', [])[:5])} #Shorts\n\n"
            "Original fan-made animation with blocky characters and AI voices. Not affiliated with Roblox Corporation.")
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": bool(made_for_kids), "containsSyntheticMedia": False}
    if mode == "live":
        status["publishAt"] = due_iso
    return {"snippet": {"title": cap["youtube_title"].replace("<", "").replace(">", "")[:100],
                        "description": desc.replace("<", "").replace(">", "")[:4900], "tags": tags, "categoryId": "1"},
            "status": status}

def upload(video, thumb, body):
    auth = token()
    size = video.stat().st_size
    try:
        start = requests.post("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                              headers={**auth, "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"},
                              json=body, timeout=60)
    except requests.RequestException as e:
        raise Rejected(f"could not start upload: {type(e).__name__}")   # no bytes sent yet
    if start.status_code != 200:
        raise Rejected(f"HTTP {start.status_code}: {start.text[:300]}")
    try:
        with video.open("rb") as f:
            r = requests.put(start.headers["Location"], data=f, timeout=900,
                             headers={**auth, "Content-Type": "video/mp4", "Content-Length": str(size)})
    except requests.RequestException as e:
        raise Unknown(f"connection lost while uploading: {type(e).__name__}")
    if r.status_code not in (200, 201):
        err = Unknown if r.status_code >= 500 else Rejected
        raise err(f"HTTP {r.status_code}: {r.text[:300]}")
    vid = r.json()["id"]
    if thumb and thumb.exists():
        try:  # optional: needs a verified channel, and Shorts feeds often ignore it
            requests.post(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
                          headers={**auth, "Content-Type": "image/jpeg"}, data=thumb.read_bytes(), timeout=120)
        except requests.RequestException:
            pass
    return vid

def find_by_title(title):
    """Reconcile an Unknown upload: look through the channel's latest uploads."""
    auth = token()
    r = requests.get(f"{API}/channels", params={"part": "contentDetails", "mine": "true"}, headers=auth, timeout=60)
    r.raise_for_status()
    playlist = r.json()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    r = requests.get(f"{API}/playlistItems", params={"part": "snippet", "playlistId": playlist, "maxResults": 25},
                     headers=auth, timeout=60)
    r.raise_for_status()
    return next((i["snippet"]["resourceId"]["videoId"] for i in r.json()["items"] if i["snippet"]["title"] == title), None)

def status(vid, mode):
    r = requests.get(f"{API}/videos", params={"part": "status", "id": vid}, headers=token(), timeout=60)
    r.raise_for_status()
    items = r.json()["items"]
    if not items:
        return "failed", "video no longer exists on YouTube"
    s = items[0]["status"]
    if s.get("uploadStatus") in ("failed", "rejected", "deleted"):
        return "blocked", f"YouTube {s.get('uploadStatus')}: {s.get('rejectionReason') or s.get('failureReason')}"
    if s["privacyStatus"] == "public" or (mode == "test" and s.get("uploadStatus") == "processed"):
        return "published", f"https://youtube.com/shorts/{vid}"
    return "scheduled", ""
