"""Original procedurally synthesised music + sound effects (no copyright claims, no downloads)."""
import numpy as np

SR = 24000

def _t(sec):
    return np.arange(int(sec * SR)) / SR

def _env(n, a=0.01, r=0.2):
    e = np.ones(n)
    na, nr = min(n, int(a * SR)), min(n, int(r * SR))
    if na: e[:na] = np.linspace(0, 1, na)
    if nr: e[-nr:] *= np.linspace(1, 0, nr)
    return e

def _note(f, sec, kind="soft"):
    t = _t(sec)
    w = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t) + 0.1 * np.sin(6 * np.pi * f * t)
    if kind == "pluck":
        w *= np.exp(-6 * t)
    return w * _env(len(t), 0.01 if kind == "pluck" else 0.15, 0.1)

def music(mood, seconds, seed):
    rng = np.random.default_rng(seed)
    bpm = {"comedy": 120, "suspense": 80, "drama": 70, "horror": 55, "action": 132, "happy": 112}[mood]
    minor = mood in ("suspense", "drama", "horror", "action")
    root = 110 * 2 ** (rng.integers(-3, 4) / 12)
    scale = [0, 2, 3, 5, 7, 8, 10] if minor else [0, 2, 4, 5, 7, 9, 11]
    prog = [0, 5, 3, 4] if minor else [0, 4, 5, 3]
    beat = 60 / bpm
    out = np.zeros(int((seconds + 2) * SR))
    def add(at, w, g):
        i = int(at * SR)
        j = min(len(out), i + len(w))
        if j > i: out[i:j] += w[: j - i] * g
    pattern = rng.permutation([0, 2, 4, 2, 7, 4, 2, 4])
    bar = 0
    while bar * 4 * beat < seconds:
        deg = prog[bar % 4]
        semis = lambda d: scale[d % 7] + 12 * (d // 7)
        at = bar * 4 * beat
        for d in (0, 2, 4):
            add(at, _note(root * 2 * 2 ** (semis(deg + d) / 12), 4 * beat), 0.10)
        add(at, _note(root / 2 * 2 ** (semis(deg) / 12), 2 * beat), 0.3)
        add(at + 2 * beat, _note(root / 2 * 2 ** (semis(deg) / 12), 2 * beat), 0.25)
        if mood in ("comedy", "happy", "action"):
            for k in range(8):
                add(at + k * beat / 2, _note(root * 4 * 2 ** (semis(deg + int(pattern[k])) / 12), beat / 2, "pluck"), 0.16)
        elif mood in ("suspense", "horror"):
            for k in range(4):
                add(at + k * beat, _note(root * 8 * 2 ** (rng.choice([0, 1, 6]) / 12), beat * 0.6, "pluck"), 0.07)
        bar += 1
    out = out[: int(seconds * SR)]
    out *= _env(len(out), 0.3, 1.5)
    return out / (np.abs(out).max() + 1e-9)

def sfx(name, seed=0):
    rng = np.random.default_rng(seed)
    if name == "whoosh":
        n = rng.standard_normal(len(_t(0.45)))
        n = np.convolve(n, np.ones(12) / 12, "same")
        w = n * np.sin(np.linspace(0, np.pi, len(n))) ** 3
    elif name == "boom":
        t = _t(1.0)
        w = np.sin(2 * np.pi * (70 * t - 22 * t * t)) * np.exp(-4 * t)
    elif name == "ding":
        t = _t(0.8)
        w = (np.sin(2 * np.pi * 1320 * t) + 0.5 * np.sin(2 * np.pi * 1980 * t)) * np.exp(-5 * t)
    elif name == "sting":
        w = sum(_note(f, 1.0, "soft") for f in (220, 233, 311, 466)) * np.exp(-3 * _t(1.0))
    elif name == "pop":
        t = _t(0.12)
        w = np.sin(2 * np.pi * (300 * t + 2500 * t * t)) * np.exp(-25 * t)
    elif name == "heartbeat":
        t = _t(0.2)
        th = np.sin(2 * np.pi * 55 * t) * np.exp(-18 * t)
        w = np.zeros(int(0.9 * SR))
        for at in (0, 0.25, 0.6):
            i = int(at * SR); w[i:i + len(th)] += th
    elif name == "knock":
        t = _t(0.1)
        k = (np.sin(2 * np.pi * 180 * t) + 0.3 * rng.standard_normal(len(t))) * np.exp(-40 * t)
        w = np.zeros(int(0.7 * SR))
        for at in (0, 0.2, 0.4):
            i = int(at * SR); w[i:i + len(k)] += k
    elif name == "scratch":
        t = _t(0.35)
        w = np.sign(np.sin(2 * np.pi * (600 * t - 700 * t * t))) * 0.5 * _env(len(t), 0.01, 0.1)
    else:
        return np.zeros(0)
    return w / (np.abs(w).max() + 1e-9)
