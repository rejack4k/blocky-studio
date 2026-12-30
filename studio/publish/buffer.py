"""TikTok, Instagram Reels and Facebook Reels through Buffer's official GraphQL API.
Buffer is an approved partner of those platforms, so no developer-app review is needed."""
import os
import requests
from .errors import Rejected, Unknown

URL = "https://api.buffer.com"

def gql(query, variables=None):
    r = requests.post(URL, json={"query": query, "variables": variables or {}}, timeout=90,
                      headers={"Authorization": f"Bearer {os.environ['BUFFER_API_KEY']}"})
    if r.status_code >= 500:
        raise Unknown(f"Buffer HTTP {r.status_code}")
    try:
        body = r.json()
    except ValueError:
        raise Unknown(f"Buffer unreadable reply, HTTP {r.status_code}")
    if r.status_code >= 400 or (body.get("errors") and not body.get("data")):
        raise Rejected(f"Buffer: {str(body.get('errors') or body)[:300]}")
    return body["data"]

def channels():
    found = {}
    for org in gql("query { account { organizations { id } } }")["account"]["organizations"]:
        q = "query($input: ChannelsInput!) { channels(input: $input) { id name service } }"
        for c in gql(q, {"input": {"organizationId": org["id"]}})["channels"]:
            found.setdefault(c["service"], c["id"])
    return found

def post_input(platform, channel_id, story, video_url, due_iso, mode, ai_label, made_for_kids=False):
    cap = story["captions"]
    tags = " ".join(cap.get("hashtags", [])[:5])
    if platform == "youtube":
        title = cap["youtube_title"].replace("<", "").replace(">", "")[:100]
        meta = {"title": title, "categoryId": "1", "type": "short", "privacy": "public",
                "madeForKids": bool(made_for_kids), "isAiGenerated": ai_label}
        text = (f"{cap['youtube_description']}\n\n{tags} #Shorts\n\nOriginal fan-made animation with AI voices. "
                "Not affiliated with Roblox Corporation.").replace("<", "").replace(">", "")[:4900]
        data = {"channelId": channel_id, "text": text, "schedulingType": "automatic", "mode": "customScheduled",
                "dueAt": due_iso, "needsApproval": False, "assets": [{"video": {"url": video_url}}],
                "metadata": {"youtube": meta}}
        if mode == "test":
            data["saveToDraft"] = True
        return data
    meta = {"instagram": {"type": "reel", "shouldShareToFeed": True, "isAiGenerated": ai_label},
            "facebook": {"type": "reel"},
            "tiktok": {"isAiGenerated": ai_label}}[platform]
    asset = {"url": video_url}
    if platform != "facebook":
        asset["metadata"] = {"thumbnailOffset": 700}
    data = {"channelId": channel_id, "text": f"{cap[platform]}\n\n{tags}"[:2100], "schedulingType": "automatic",
            "mode": "customScheduled", "dueAt": due_iso, "needsApproval": False, "assets": [{"video": asset}], "metadata": {platform: meta}}
    if mode == "test":
        data["saveToDraft"] = True
    return data

def create(data):
    q = """mutation($input: CreatePostInput!) { createPost(input: $input) {
             __typename ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"""
    try:
        res = gql(q, {"input": data})["createPost"]
    except requests.ConnectionError as e:
        raise Unknown(f"connection problem: {type(e).__name__}")
    except requests.Timeout:
        raise Unknown("timed out")
    if res["__typename"] != "PostActionSuccess":
        if res["__typename"] == "UnexpectedError":
            raise Unknown(res.get("message", "unexpected error"))
        raise Rejected(f"{res['__typename']}: {res.get('message')}")
    return res["post"]["id"]

def status(post_id, mode):
    q = "query($input: PostInput!) { post(input: $input) { status externalLink error { message } } }"
    p = gql(q, {"input": {"id": post_id}})["post"]
    if p["status"] == "sent" or (mode == "test" and p["status"] == "draft"):
        return "published", p.get("externalLink") or f"Buffer {p['status']}"
    if p["status"] == "error":
        return "failed", (p.get("error") or {}).get("message", "publishing error")
    return "scheduled", ""
