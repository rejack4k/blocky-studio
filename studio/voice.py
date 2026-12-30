"""Voiceover (Kokoro, open-weights, runs on CPU) and the master timeline."""
import subprocess
from functools import lru_cache
import numpy as np
import soundfile as sf
from . import audio
from .config import ASSETS
from .story import NARRATOR_VOICE

SR = audio.SR
GAP = 0.3
SCENE_GAP = 0.6

@lru_cache(maxsize=1)
def _engine():
    from kokoro_onnx import Kokoro
    return Kokoro(str(ASSETS / "kokoro-v1.0.int8.onnx"), str(ASSETS / "voices-v1.0.bin"))

def say(text, voice, pitch=1.0, tempo=1.0):
    lang = "en-gb" if voice.startswith("b") else "en-us"
    w, sr = _engine().create(text, voice=voice, speed=tempo / pitch, lang=lang)
    assert sr == SR
    if abs(pitch - 1) > 0.01:  # resample: raises pitch and restores the speed
        idx = np.arange(0, len(w) - 1, pitch)
        w = np.interp(idx, np.arange(len(w)), w)
    loud = np.where(np.abs(w) > 0.01)[0]
    if len(loud) == 0:
        raise RuntimeError(f"silent voice line: {text!r}")
    return w[max(0, loud[0] - 600): loud[-1] + 1200].astype(np.float32)

# No free child voices exist in Kokoro, so adult voices are pitched up. One per character.
KID_VOICES = [("af_heart", 1.45), ("af_nova", 1.58), ("af_bella", 1.38), ("af_sarah", 1.52)]
KID_NARRATOR = ("bf_emma", 1.40)

# "shorts": quick, bright, energetic; keeps boys and girls sounding different.
SHORTS = {"f": [("af_heart", 1.16), ("af_bella", 1.10), ("af_nova", 1.22)],
          "m": [("am_puck", 1.18), ("am_michael", 1.10), ("am_fenrir", 1.05)]}
SHORTS_NARRATOR = ("af_sarah", 1.08)
SHORTS_TEMPO = 1.1

# "dramatic": lower and serious. Each character keeps their own voice, pitched down.
DRAMATIC_NARRATOR = ("am_onyx", 0.9)
DEEPER = 0.88

def voice_for(chars, speaker, style):
    c = chars.get(speaker)
    kids = style == "kids"
    if style == "dramatic":
        return (c["voice"], c["pitch"] * DEEPER) if c else DRAMATIC_NARRATOR
    if style == "shorts":
        if not c:
            return SHORTS_NARRATOR
        sex = c["voice"][1]                       # af_/am_/bf_/bm_
        same = [k for k, v in chars.items() if v["voice"][1] == sex]
        return SHORTS[sex][same.index(speaker) % len(SHORTS[sex])]
    if kids:
        return KID_VOICES[list(chars).index(speaker) % len(KID_VOICES)] if c else KID_NARRATOR
    return (c["voice"], c["pitch"]) if c else (NARRATOR_VOICE, 1.0)

def build(story, workdir, fps, seed, style="normal"):
    """Creates mix.wav + timeline (every picture, sound and subtitle time comes from here)."""
    chars = {c["id"]: c for c in story["characters"]}
    t, clips, cues, sounds = 0.15, [], [], []
    for si, scene in enumerate(story["scenes"]):
        if si:
            sounds.append((t, audio.sfx("whoosh", seed + si) * 0.5))
            t += SCENE_GAP
        for li, ln in enumerate(scene["lines"]):
            c = chars.get(ln["speaker"])
            w = say(ln["text"], *voice_for(chars, ln["speaker"], style),
                    tempo=SHORTS_TEMPO if style == "shorts" else 1.0)
            w = w / (np.abs(w).max() + 1e-9) * 0.8
            dur = len(w) / SR
            cues.append({"start": round(t, 3), "end": round(t + dur, 3), "scene": si, "line": li, **ln,
                         "name": c["name"] if c else "", "color": c["shirt"] if c else "#FFFFFF"})
            clips.append((t, w))
            if ln["sfx"] != "none":
                sounds.append((max(0, t - 0.1), audio.sfx(ln["sfx"], seed + li) * 0.35))
            t += dur + GAP
    total = t + 0.9
    n = int(total * SR)
    speech, fx = np.zeros(n), np.zeros(n)
    for track, items in ((speech, clips), (fx, sounds)):
        for at, w in items:
            i = int(at * SR); j = min(n, i + len(w))
            track[i:j] += w[: j - i]
    bed = audio.music(story["mood"], total, seed)
    # duck the music under dialogue
    win = int(0.25 * SR)
    power = np.convolve((np.abs(speech) > 0.02).astype(float), np.ones(win) / win, "same")
    mix = speech + fx + bed * (0.22 - 0.14 * np.clip(power, 0, 1))
    mix = np.clip(mix / max(1.0, np.abs(mix).max()), -1, 1)
    sf.write(workdir / "mix.wav", mix, SR)
    nframes = int(np.ceil(total * fps))
    hop = SR / fps
    env = np.array([np.sqrt(np.mean(speech[int(i * hop): int((i + 1) * hop)] ** 2)) if int(i * hop) < n else 0
                    for i in range(nframes)])
    env = np.clip(env / (np.percentile(env[env > 0.01], 90) if (env > 0.01).any() else 1), 0, 1)
    return {"fps": fps, "duration": total, "frames": nframes, "cues": cues, "mouth": [round(float(v), 3) for v in env]}
