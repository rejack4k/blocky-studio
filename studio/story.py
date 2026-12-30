"""Automatic story writer: Gemini free tier -> strict validation -> originality check."""
import json, os, random, re, time
import requests

SETTINGS = ["home", "poor_house", "mansion", "classroom", "school_yard", "street",
            "haunted_house", "military_base", "rooftop", "shop"]
EMOTIONS = ["neutral", "happy", "sad", "angry", "surprised", "scared", "smug", "crying"]
ACTIONS = ["talk", "idle", "wave", "point", "jump", "shake", "laugh", "cheer", "enter", "exit", "step_forward", "fall"]
SHOTS = ["wide", "medium", "closeup"]
SFX = ["none", "whoosh", "boom", "ding", "sting", "pop", "heartbeat", "knock", "scratch"]
MOODS = ["comedy", "suspense", "drama", "horror", "action", "happy"]
VOICES = ["af_heart", "af_bella", "af_sarah", "af_nova", "am_michael", "am_puck", "am_adam", "am_fenrir", "bf_emma", "bm_george"]
NARRATOR_VOICE = "bm_fable"
HAIR = ["short", "long", "spiky", "ponytail", "bald", "cap", "bun"]
ACCESSORY = ["none", "glasses", "crown", "cape", "helmet", "tie", "bow"]
BANNED = re.compile(r"\b(kill(ed|ing)? (him|her|my)self|suicide|sex\w*|naked|drugs?|cocaine|vodka|beer|gun(s|shot)?|blood\w*|stab\w*|robux|free money|subscribe or)\b", re.I)

PROMPT = """You write ORIGINAL 3D blocky-avatar cartoon stories for a vertical short-video channel.
Audience includes children: no gore, weapons use, romance, drugs, self-harm, hate, real people,
brands, other creators' characters, giveaways or "Robux". Scares are spooky, never graphic.
Category: {category}. Twist style: {twist}. Seed object that must matter to the plot: {seed}.
Do NOT resemble any of these previous stories:
{history}

Rules:
- 230 to 255 spoken words in total (this becomes 65-80 seconds). Excited, energetic dialogue.
- The FIRST line is a shocking, curiosity-raising line under 10 words, shot "closeup".
- 2 to 4 characters, 2 to 4 scenes, 18 to 30 lines. Lines are under 20 words.
- Conflict rises, then a surprise twist that was fairly set up, then a satisfying last line.
- Use "narrator" sparingly; mostly dialogue.
- Each scene "cast" lists the character ids present (max 3); every speaker is in cast.

Return ONLY JSON:
{{"title": "...(<60 chars)", "logline": "one sentence", "category": "{category}", "mood": one of {moods},
 "characters": [{{"id":"c1","name":"...","voice": one of {voices},
    "pitch": number 0.92-1.18, "skin":"#rrggbb","hair": one of {hair},"hair_color":"#rrggbb",
    "shirt":"#rrggbb","pants":"#rrggbb","accessory": one of {acc}}}],
 "scenes": [{{"setting": one of {settings}, "night": true|false, "cast":["c1","c2"],
    "lines":[{{"speaker":"c1"|"narrator","text":"...","emotion": one of {emotions},
               "action": one of {actions},"shot": one of {shots},"sfx": one of {sfx}}}]}}],
 "thumbnail": {{"text":"2-4 WORDS","character":"c1","emotion":"surprised"}},
 "captions": {{"youtube_title":"<90 chars","youtube_description":"2 sentences","tags":["..."],
    "tiktok":"short caption","instagram":"caption","facebook":"caption","hashtags":["#..."]}}}}
"""
TWISTS = ["the villain was protecting them", "the poor character secretly owns it",
          "the narrator's assumption was wrong", "a tiny early detail solves everything",
          "the pet or object was the cause", "the test was for someone else",
          "both friends planned the same surprise", "time order was not what it seemed"]
SEEDS = ["a broken watch", "a lunchbox", "an old map", "a red umbrella", "a birthday cake", "a locked box",
         "a lost glove", "a paper crown", "a flashlight", "a library card", "a toy robot", "a single coin"]

class StoryError(Exception):
    pass

def _words(s):
    return set(re.findall(r"[a-z]{4,}", s.lower()))

def too_similar(story, history):
    mine = _words(story["title"] + " " + story["logline"])
    for h in history:
        theirs = _words(h.get("title", "") + " " + h.get("logline", ""))
        if h.get("title", "").lower() == story["title"].lower():
            return True
        if mine and theirs and len(mine & theirs) / len(mine | theirs) > 0.35:
            return True
    return False

def validate(s):
    """Raise StoryError on anything the renderer or publisher cannot safely use."""
    try:
        ids = [c["id"] for c in s["characters"]]
        assert 2 <= len(ids) <= 4 and len(set(ids)) == len(ids) and "narrator" not in ids, "bad characters"
        for c in s["characters"]:
            assert c["voice"] in VOICES and c["hair"] in HAIR and c["accessory"] in ACCESSORY, "bad character option"
            c["pitch"] = min(1.18, max(0.92, float(c.get("pitch", 1))))
            for k in ("skin", "hair_color", "shirt", "pants"):
                assert re.fullmatch(r"#[0-9a-fA-F]{6}", c[k]), "bad colour"
        lines = []
        assert s["mood"] in MOODS and 1 <= len(s["scenes"]) <= 5, "bad mood/scenes"
        for sc in s["scenes"]:
            assert sc["setting"] in SETTINGS, "unknown setting"
            assert 1 <= len(sc["cast"]) <= 3 and set(sc["cast"]) <= set(ids), "bad cast"
            for ln in sc["lines"]:
                assert ln["speaker"] == "narrator" or ln["speaker"] in sc["cast"], "speaker not in scene"
                for k, allowed, default in (("emotion", EMOTIONS, "neutral"), ("action", ACTIONS, "talk"),
                                            ("shot", SHOTS, "medium"), ("sfx", SFX, "none")):
                    if ln.get(k) not in allowed:
                        ln[k] = default
                assert 0 < len(ln["text"].split()) <= 30, "line length"
                lines.append(ln["text"])
        n = sum(len(t.split()) for t in lines)
        assert 215 <= n <= 270, f"word count {n} outside 215-270"
        cap = s["captions"]
        for k in ("youtube_title", "youtube_description", "tiktok", "instagram", "facebook"):
            assert cap[k].strip(), f"missing caption {k}"
        assert s["thumbnail"]["character"] in ids and s["thumbnail"]["text"].strip(), "bad thumbnail"
        blob = " ".join(lines + [s["title"], s["logline"], s["thumbnail"]["text"]] +
                        [str(v) for v in cap.values()])
        hit = BANNED.search(blob)
        assert not hit, f"blocked wording: {hit.group(0) if hit else ''}"
    except (AssertionError, KeyError, TypeError, ValueError, AttributeError) as e:
        raise StoryError(str(e) or repr(e))
    return s

def call_gemini(model, prompt):
    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                      headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=180,
                      json={"contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"responseMimeType": "application/json", "temperature": 1.1}})
    if r.status_code != 200:
        raise StoryError(f"{model} HTTP {r.status_code}: {r.text[:200]}")
    try:
        parts = r.json()["candidates"][0]["content"]["parts"]
        return json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
    except (KeyError, IndexError, ValueError) as e:
        raise StoryError(f"{model}: unreadable reply ({e})")

def generate(cfg, history, category, avoid=()):
    # `avoid` = other creators' titles: checked here, never put in the prompt
    recent = "\n".join(f"- {h['title']}: {h['logline']}" for h in history[-60:]) or "- (none yet)"
    errors = []
    for attempt in range(6):
        model = cfg["story"]["models"][attempt % len(cfg["story"]["models"])]
        prompt = PROMPT.format(category=category, twist=random.choice(TWISTS), seed=random.choice(SEEDS),
                               history=recent, moods=MOODS, voices=VOICES, hair=HAIR, acc=ACCESSORY,
                               settings=SETTINGS, emotions=EMOTIONS, actions=ACTIONS, shots=SHOTS, sfx=SFX)
        if errors:
            prompt += f"\nYour previous attempt was rejected: {errors[-1]}. Fix it."
        try:
            story = validate(call_gemini(model, prompt))
            if any(too_similar(story, [a]) or story["title"].lower() == a["title"].lower() for a in avoid):
                raise StoryError("title too close to an existing popular video")
            if too_similar(story, history):
                raise StoryError("too similar to an earlier story")
            return story
        except (StoryError, requests.RequestException) as e:
            errors.append(str(e))
            time.sleep(5 * (attempt + 1))
    raise StoryError("could not write a valid story: " + " | ".join(errors[-3:]))
