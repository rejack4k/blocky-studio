"""Word-highlighted captions (ASS), timed from the voiceover itself."""

def _ts(x):
    cs = int(round(x * 100))
    return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"

def _bgr(hex_):
    h = hex_.lstrip("#")
    return f"&H{h[4:6]}{h[2:4]}{h[0:2]}&"

HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,74,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,7,3,2,90,90,470,1
Style: Name,DejaVu Sans,46,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,90,90,690,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

def write(timeline, path):
    out = [HEAD]
    for c in timeline["cues"]:
        words = c["text"].replace("{", "(").replace("}", ")").replace("\\", "").split()
        chunks = [words[i:i + 4] for i in range(0, len(words), 4)]
        total = sum(len(w) + 1 for w in words)
        t = c["start"]
        if c["name"]:
            name = c["name"].upper().replace("{", "").replace("}", "")
            out.append(f"Dialogue: 0,{_ts(c['start'])},{_ts(c['end'])},Name,,0,0,0,,{{\\3c{_bgr(c['color'])}\\bord9}}{name}\n")
        for chunk in chunks:
            for i, w in enumerate(chunk):
                d = (c["end"] - c["start"]) * (len(w) + 1) / total
                text = " ".join(f"{{\\1c&H00E5FF&}}{x}{{\\1c&HFFFFFF&}}" if j == i else x for j, x in enumerate(chunk))
                out.append(f"Dialogue: 0,{_ts(t)},{_ts(t + d)},Cap,,0,0,0,,{text}\n")
                t += d
    path.write_text("".join(out), encoding="utf-8")
