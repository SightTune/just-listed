"""Background music written by the script itself, so nothing needs a license.

Four moods composed by rule, and two public-domain pieces (Pachelbel, Bach).
"""
import numpy as np

RATE = 48000
RECIPES = {
    "warm": dict(bpm=76, per=8, chords=[[60, 64, 67], [59, 62, 67], [57, 60, 64], [57, 60, 65]], bass=[48, 43, 45, 41],
                 pattern=[0, 2, 3, 2, 1, 2, 3, 2], pluck=0.9, every=4, decay=1.6, chance=0, pad=0.20, arp=0.22, low=0.30, bell=0, seed=11),
    "bright": dict(bpm=100, per=4, chords=[[62, 66, 69], [59, 62, 66], [59, 62, 67], [61, 64, 69]], bass=[50, 47, 43, 45],
                   pattern=[0, 2, 1, 2, 3, 2, 1, 2], pluck=0.45, every=1, decay=0.35, chance=0, pad=0.12, arp=0.26, low=0.32, bell=0, seed=23),
    "calm": dict(bpm=62, per=8, chords=[[53, 57, 60, 64], [57, 60, 64, 67], [50, 57, 60, 65], [46, 53, 57, 62]], bass=[41, 45, 38, 46],
                 pattern=[0, None, None, None, 2, None, None, None], pluck=2.0, every=8, decay=3.0, chance=0.35, pad=0.26, arp=0.14, low=0.24, bell=0.10, seed=37),
    "elegant": dict(bpm=68, per=8, chords=[[57, 60, 64, 71], [53, 57, 60, 64], [55, 60, 64, 71], [55, 59, 62, 69]], bass=[45, 41, 48, 43],
                    pattern=[0, None, 2, None, 3, None, 1, None], pluck=1.5, every=4, decay=2.2, chance=0.2, pad=0.18, arp=0.24, low=0.26, bell=0.07, seed=53),
}
CHOICES = [*RECIPES, "canon", "prelude"]
BELL = [(1, 1, 2.5), (2.76, 0.35, 1.0), (5.4, 0.12, 0.45)]
TAU = 2 * np.pi


def pluck(d):
    return [(1, 1, d), (2, 0.45, d * 0.5), (3, 0.18, d * 0.3), (4, 0.08, d * 0.2)]


def low_partials(d):
    return [(1, 1, d), (2, 0.35, d * 0.6)]


def freq(note):
    return 440 * 2 ** ((note - 69) / 12)


class Seeded:
    def __init__(self, seed):
        self.s = seed

    def next(self):
        self.s = (self.s * 6364136223846793005 + 1442695040888963407) & (2 ** 64 - 1)
        return (self.s >> 11) / 2 ** 53

    def range(self, a, b):
        return a + (b - a) * self.next()

    def int(self, n):
        return min(n - 1, int(self.next() * n))


def add_pad(out, note, start, stop, level, phase):
    a, b = int(start * RATE), min(out.shape[1], int((stop + 1.8) * RATE))
    if b <= a:
        return
    t = np.arange(b - a, dtype=np.float32) / RATE
    env = np.minimum(1, t / 1.2)
    env = env * env * (3 - 2 * env)
    env *= np.where(t > stop - start, np.maximum(0, 1 - (t - (stop - start)) / 1.8) ** 2, 1)
    gain = env * (1 + 0.08 * np.sin(TAU * 0.23 * t + phase * 6)) * level
    for side, (cents, shift) in enumerate([(-4, 0), (4, 0.5)]):
        x = TAU * (freq(note) * 2 ** (cents / 1200) * t + phase + shift)
        out[side, a:b] += gain * (np.sin(x) + 0.3 * np.sin(2 * x) + 0.12 * np.sin(3 * x) + 0.05 * np.sin(4 * x)) / 1.47


def add_struck(out, note, time, level, pan, partials):
    a = int(time * RATE)
    if a < 0 or a >= out.shape[1]:
        return
    b = min(out.shape[1], a + int(min(6, max(p[2] for p in partials) * 5) * RATE))
    t = np.arange(b - a, dtype=np.float32) / RATE
    wave = np.zeros(b - a, np.float32)
    for ratio, amp, decay in partials:
        if freq(note) * ratio / RATE < 0.45:
            wave += amp * np.exp(-t / decay) * np.sin(TAU * freq(note) * ratio * t)
    wave *= np.minimum(1, t / 0.004)
    angle = (pan + 1) * np.pi / 4
    out[0, a:b] += wave * level * np.cos(angle)
    out[1, a:b] += wave * level * np.sin(angle)


def mood(r, duration, out):
    rng, beat = Seeded(r["seed"]), 60 / r["bpm"]
    eighth, chord_len, bar = beat / 2, beat * r["per"], beat * 4
    ending = int((duration - 3.5) / bar) * bar if duration > 8 else 0
    count = len(r["chords"])

    def chord_at(t):
        return 0 if t >= ending else int(t / chord_len + 1e-9) % count

    s = 0.0
    while s < duration:
        chord = r["chords"][chord_at(s)]
        e = duration if s >= ending else min((int(s / chord_len + 1e-9) + 1) * chord_len, ending)
        for k, note in enumerate(chord):
            add_pad(out, note, s, e, r["pad"] / len(chord) ** 0.5, k * 0.37)
        s = max(e, s + 0.01)
    step = 0
    while step * eighth < ending:
        t, idx = step * eighth, r["pattern"][step % len(r["pattern"])]
        if idx is not None:
            chord = r["chords"][chord_at(t)]
            tones = [*chord, chord[0] + 12]
            jitter, vel = rng.range(-0.008, 0.008), rng.range(0.8, 1)
            add_struck(out, tones[min(idx, len(tones) - 1)] + 12, max(0, t + jitter), r["arp"] * vel, 0.25 if step % 2 else -0.25, pluck(r["pluck"]))
        step += 1
    hit = 0
    while hit * beat * r["every"] < ending:
        t = hit * beat * r["every"]
        add_struck(out, r["bass"][chord_at(t)], t, r["low"] * (0.85 if hit % 2 else 1), 0, low_partials(r["decay"]))
        hit += 1
    k = 1
    while r["chance"] > 0 and k * beat * 2 < ending:
        t = k * beat * 2
        if rng.range(0, 1) < r["chance"]:
            chord = r["chords"][chord_at(t)]
            note = chord[rng.int(len(chord))] + 24
            add_struck(out, note, t, r["bell"], rng.range(-0.5, 0.5), BELL)
        k += 1
    home = r["chords"][0]
    add_struck(out, r["bass"][0], ending, r["low"], 0, low_partials(max(r["decay"], 2.5)))
    for k, note in enumerate([*home, home[0] + 12]):
        add_struck(out, note + 12, ending + k * eighth, r["arp"] * 0.9, 0.2 if k % 2 else -0.2, pluck(max(r["pluck"], 1.8)))


def canon():
    bass = [50, 45, 47, 42, 43, 38, 43, 45]
    chords = [[62, 66, 69], [61, 64, 69], [62, 66, 71], [61, 66, 69], [62, 67, 71], [62, 66, 69], [62, 67, 71], [61, 64, 69]]
    tunes = [[], [78, 76, 74, 73, 71, 69, 71, 73], [74, 73, 71, 69, 67, 66, 67, 64],
             [74, 78, 81, 79, 78, 74, 78, 76, 74, 71, 74, 81, 79, 83, 81, 79]]
    notes = []
    for p, tune in enumerate(tunes):
        for b in range(8):
            notes.append((p * 8 + b, bass[b], "bass"))
            notes += [(p * 8 + b + 0.5 + k * 0.06, n, "harp") for k, n in enumerate(chords[b])]
        notes += [(p * 8 + k * 8 / len(tune), n, "melody") for k, n in enumerate(tune)]
    return dict(bpm=62, beats=32, notes=notes, chord=[62, 66, 69, 74], bass=38, seed=71)


def prelude():
    bars = [[60, 64, 67, 72, 76], [60, 62, 69, 74, 77], [59, 62, 67, 74, 77], [60, 64, 67, 72, 76], [60, 64, 69, 76, 81],
            [60, 62, 66, 69, 74], [59, 62, 67, 74, 79], [59, 60, 64, 67, 72], [57, 60, 64, 67, 72], [50, 57, 62, 66, 72],
            [55, 59, 62, 67, 71], [55, 58, 64, 67, 73], [53, 57, 62, 69, 74], [53, 56, 62, 65, 71], [52, 55, 60, 67, 72],
            [52, 53, 57, 60, 65], [50, 53, 57, 60, 65], [43, 50, 55, 59, 65], [48, 52, 55, 60, 64]]
    notes = [(b * 4 + half * 2 + k * 0.25, chord[i], "held" if i < 2 else "harp")
             for b, chord in enumerate(bars) for half in range(2) for k, i in enumerate([0, 1, 2, 3, 4, 2, 3, 4])]
    return dict(bpm=66, beats=len(bars) * 4, notes=notes, chord=[48, 55, 60, 64, 72], bass=36, seed=89)


def piece(s, duration, out):
    rng, beat = Seeded(s["seed"]), 60 / s["bpm"]
    ending = int((duration - 3.5) / beat) * beat if duration > 8 else 0
    p = 0
    while p * s["beats"] * beat < ending:
        for b, note, voice in s["notes"]:
            t = (p * s["beats"] + b) * beat
            if t >= ending:
                continue
            level, partials, pan = {"melody": (0.24, pluck(1.6), 0.1), "harp": (0.13, pluck(0.8), 0.3 if note % 2 else -0.3),
                                    "held": (0.17, pluck(2.2), -0.15), "bass": (0.30, low_partials(1.8), 0)}[voice]
            jitter, vel = rng.range(-0.006, 0.006), rng.range(0.85, 1)
            add_struck(out, note, max(0, t + jitter), level * vel, pan, partials)
        p += 1
    add_struck(out, s["bass"], ending, 0.30, 0, low_partials(3))
    for k, note in enumerate(s["chord"]):
        add_struck(out, note, ending + k * 0.09, 0.2, 0.2 if k % 2 else -0.2, pluck(2.5))


def room(x):
    """A soft hall."""
    n = int(1.8 * RATE)
    noise = np.random.default_rng(1).uniform(-1, 1, (2, n)).astype(np.float32)
    noise = (np.cumsum(noise, 1)[:, 6:] - np.cumsum(noise, 1)[:, :-6]) / 6
    ir = noise * np.exp(-4.6 * np.arange(n - 6) / n)
    ir[:, :900] = 0
    size = 1 << (x.shape[1] + n).bit_length()
    wet = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[:, :x.shape[1]]
    wet *= np.sqrt((x ** 2).mean()) / max(np.sqrt((wet ** 2).mean()), 1e-9)
    return (0.8 * x + 0.3 * wet).astype(np.float32)


def compose(name, duration):
    """Stereo samples, shape (2, n), exactly `duration` seconds long."""
    n = max(1, int(duration * RATE))
    out = np.zeros((2, n), np.float32)
    if name in RECIPES:
        mood(RECIPES[name], duration, out)
    else:
        piece({"canon": canon, "prelude": prelude}[name](), duration, out)
    out = room(out)
    fade = min(int(1.5 * RATE), n // 3)
    out[:, :min(n, 19200)] *= np.linspace(0, 1, min(n, 19200), dtype=np.float32)
    if fade:
        out[:, -fade:] *= np.linspace(1, 0, fade, dtype=np.float32) ** 2
    return out * (0.7 / max(float(np.abs(out).max()), 1e-9))
