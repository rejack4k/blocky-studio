"""What is popular right now? Official YouTube search -> THEME names only.

Nothing is downloaded. Other creators' titles never reach the story writer: they are
matched to our own category list here, and used only to reject look-alike titles."""
import datetime as dt
import re
import requests
from .publish import youtube

KEYWORDS = {   # config category -> words that signal it in a title
    "family drama": r"family|mom|dad|sister|brother|parents?|baby|adopt\w*",
    "rich versus poor": r"rich|poor|broke|billionaire|millionaire|homeless",
    "school story": r"school|teacher|class\w*|bull(y|ied|ies)|student|principal",
    "kid-friendly horror mystery": r"horror|scary|haunted|ghost|3\s?am|creepy|mystery|monster",
    "betrayal and friendship": r"friends?|bff|betray\w*|traitor|best friend",
    "military rescue": r"army|military|soldier|rescue|police",
    "superhero": r"super\s?hero|hero|superpowers?|villain",
    "funny situation": r"funny|meme|prank|lol|comedy",
    "plot twist": r"twist|secret|revenge|unexpected|was actually",
}

def popular(cfg, now=None):
    """[(title, views)] of recent short Roblox videos above the view threshold."""
    t = cfg["trends"]
    since = (now or dt.datetime.now(dt.timezone.utc)) - dt.timedelta(days=t["days"])
    auth = youtube.token()
    r = requests.get(f"{youtube.API}/search", headers=auth, timeout=60, params={
        "part": "id", "q": t["query"], "type": "video", "videoDuration": "short", "order": "viewCount",
        "safeSearch": "strict", "relevanceLanguage": "en", "maxResults": 50,
        "publishedAfter": since.strftime("%Y-%m-%dT%H:%M:%SZ")})
    r.raise_for_status()
    ids = [i["id"]["videoId"] for i in r.json().get("items", [])]
    if not ids:
        return []
    r = requests.get(f"{youtube.API}/videos", headers=auth, timeout=60,
                     params={"part": "snippet,statistics", "id": ",".join(ids)})
    r.raise_for_status()
    return [(v["snippet"]["title"], int(v["statistics"].get("viewCount", 0))) for v in r.json()["items"]
            if int(v["statistics"].get("viewCount", 0)) >= t["min_views"]]

def rank(videos, categories):
    """Our categories, most popular first. Counts videos so one giant hit cannot dominate."""
    score = {}
    for title, views in videos:
        for cat in categories:
            if cat in KEYWORDS and re.search(rf"\b({KEYWORDS[cat]})\b", title, re.I):
                n, total = score.get(cat, (0, 0))
                score[cat] = (n + 1, total + views)
    return sorted(score, key=score.get, reverse=True)

def pick(cfg, date, videos):
    """Two different themes for the day, rotating through the top four; fills gaps from config."""
    cats = cfg["story"]["categories"]
    top = rank(videos, cats)[:4]
    day = date.toordinal()
    chosen = [top[(day * 2 + i) % len(top)] for i in range(min(2, len(top)))]
    i = 0
    while len(chosen) < 2:
        c = cats[(day * 2 + i) % len(cats)]
        if c not in chosen:
            chosen.append(c)
        i += 1
    return chosen
