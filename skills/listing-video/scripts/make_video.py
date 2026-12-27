#!/usr/bin/env python3
"""Makes a property video (MP4) from photos and clips: camera moves, transitions,
a voiceover from a pasted script or a recording, music, a title and an agent card.

    python make_video.py plan.json video.mp4            make it
    python make_video.py plan.json video.mp4 --draft    small and quick, to check
    python make_video.py plan.json --timeline           only print the timing

The plan file is described in SKILL.md. Runs on this computer only: nothing is uploaded.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import tempfile
from pathlib import Path

try:
    import numpy as np
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("This needs two Python packages: python -m pip install numpy pillow")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import music  # noqa: E402
import words  # noqa: E402

RATE, FPS = music.RATE, 30
SIZES = {"reel": (1080, 1920), "landscape": (1920, 1080), "square": (1080, 1080)}
MOTIONS = {  # crossfade, seconds for a silent photo, then the camera's limits
    "standard": dict(fade=0.6, hold=2.8, zoom=1.10, pan=0.70, ease=0.5, pan_speed=0.30, zoom_rate=0.035),
    "luxury": dict(fade=1.0, hold=3.5, zoom=1.07, pan=0.50, ease=0.8, pan_speed=0.18, zoom_rate=0.020),
    "energetic": dict(fade=0.3, hold=1.8, zoom=1.16, pan=0.90, ease=0.2, pan_speed=0.45, zoom_rate=0.060),
}
TRANSITIONS = ["crossfade", "fadeBlack", "flash", "slide", "wipe", "zoom", "mix", "cut"]
MIX = ["slide", "crossfade", "zoom", "crossfade", "wipe", "crossfade", "flash", "crossfade"]
MOVES = ["auto", "zoomIn", "zoomOut", "panLeft", "panRight", "panUp", "panDown", "still"]
CLIPS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
END_CARD = 4.0
MAX_SHOTS, MAX_SECONDS = 60, 600


class Problem(Exception):
    """Something the person can fix, said in plain words."""


# ---- Tools ----

def ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise Problem("ffmpeg is missing. Install it, or run: python -m pip install imageio-ffmpeg")


def run(args, **kw):
    return subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", *map(str, args)], capture_output=True, **kw)


def read_sound(path):
    r = run(["-v", "error", "-i", path, "-vn", "-ac", 2, "-ar", RATE, "-f", "f32le", "-"])
    x = np.frombuffer(r.stdout[:len(r.stdout) // 8 * 8], np.float32)
    if r.returncode or not len(x):
        raise Problem(f"Couldn't read any sound from {Path(path).name}.")
    return x.reshape(-1, 2).T.copy()


def clip_seconds(path):
    text = run(["-i", path]).stderr.decode("utf-8", "replace")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    if "Video:" not in text or not m:
        raise Problem(f"Couldn't read {Path(path).name} as a video clip.")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


def smooth(x):
    u = min(max(x, 0.0), 1.0)
    return u * u * (3 - 2 * u)


# ---- The plan file ----

def load_plan(path):
    try:
        plan = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError:
        raise Problem(f"There's no plan file at {path}.")
    except ValueError as e:
        raise Problem(f"The plan file isn't valid JSON: {e}")
    if not isinstance(plan, dict) or not isinstance(plan.get("shots"), list) or not plan["shots"]:
        raise Problem('The plan needs a "shots" list with at least one photo or clip.')
    known = {"format", "motion", "transition", "font", "brand", "music", "music_file", "music_volume", "voice_speed",
             "voice_file", "listing", "agent", "shots"}
    if set(plan) - known:
        raise Problem(f"The plan has settings this doesn't know: {', '.join(sorted(set(plan) - known))}.")
    for key, options, default in [("format", SIZES, "reel"), ("motion", MOTIONS, "standard"), ("transition", TRANSITIONS, "crossfade"),
                                  ("font", words.FONTS, "modern"), ("music", ["none", *music.CHOICES], "none")]:
        plan[key] = plan.get(key) or default
        if not isinstance(plan[key], str) or plan[key] not in options:
            raise Problem(f'"{key}" can be {", ".join(options)}, not {plan[key]!r}.')
    plan["brand"] = plan.get("brand") or "#1f4f78"
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(plan["brand"])):
        raise Problem('"brand" is a color like #1f4f78.')
    for key, low, high, default in [("music_volume", 0, 1, 0.5), ("voice_speed", 0.7, 1.4, 1.0)]:
        plan[key] = number(plan.get(key, default), key, low, high)
    for key in ("listing", "agent"):
        part = plan.get(key) or {}
        if not isinstance(part, dict):
            raise Problem(f'"{key}" is a group of settings, like {{"name": "..."}}.')
        plan[key] = {k: str(v).strip() for k, v in part.items() if v is not None}
    base = Path(path).resolve().parent
    plan["voice_file"] = locate(plan.get("voice_file"), base)
    plan["music_file"] = locate(plan.get("music_file"), base)
    plan["agent"]["photo"] = locate(plan["agent"].get("photo"), base)
    if len(plan["shots"]) > MAX_SHOTS:
        raise Problem(f"That's {len(plan['shots'])} shots. The most is {MAX_SHOTS}.")
    shots = []
    for i, s in enumerate(plan["shots"], 1):
        s = {"file": s} if isinstance(s, str) else s
        if not isinstance(s, dict) or not s.get("file"):
            raise Problem(f'Shot {i} needs a "file".')
        if set(s) - {"file", "say", "move", "seconds", "start"}:
            raise Problem(f"Shot {i} has settings this doesn't know: {', '.join(sorted(set(s) - {'file', 'say', 'move', 'seconds', 'start'}))}.")
        s = dict(s, path=locate(s["file"], base), say=" ".join(str(s.get("say") or "").split()), move=s.get("move") or "auto")
        if s["move"] not in MOVES:
            raise Problem(f'Shot {i}: "move" can be {", ".join(MOVES)}.')
        if s.get("seconds") is not None:
            s["seconds"] = number(s["seconds"], f"seconds (shot {i})", 0.5, 60)
        s["start"] = number(s.get("start") or 0, f"start (shot {i})", 0, 36000)
        s["clip"] = s["path"].suffix.lower() in CLIPS
        shots.append(s)
    plan["shots"] = shots
    if plan["voice_file"] and any(s["say"] for s in shots):
        raise Problem('Use either "voice_file" (a recording) or "say" lines (their script), not both.')
    return plan


def number(v, name, low, high):
    try:
        x = float(v)
    except (TypeError, ValueError):
        x = float("nan")
    if not low <= x <= high:
        raise Problem(f'"{name}" is a number from {low:g} to {high:g}.')
    return x


def locate(name, base):
    if not name:
        return None
    p = Path(str(name)).expanduser()
    p = p if p.is_absolute() else base / p
    if not p.is_file():
        raise Problem(f"Can't find the file {name}.")
    return p


def open_photo(path):
    if path.suffix.lower() in {".heic", ".heif"}:
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
        except ImportError:
            raise Problem(f"{path.name} is an iPhone HEIC photo. Run: python -m pip install pillow-heif, then try again.")
    try:
        image = Image.open(path)
        image.draft("RGB", (4096, 4096))
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA", "P"):
            image = image.convert("RGBA")
            white = Image.new("RGBA", image.size, "white")
            image = Image.alpha_composite(white, image)
        return image.convert("RGB")
    except Exception:
        raise Problem(f"Couldn't open {path.name} as a photo.")


# ---- The voice ----

class Voice:
    """Reads the person's script with the computer's own basic voice. No AI voice is included or downloaded."""

    def __init__(self, speed, folder):
        self.speed, self.folder, self.count = speed, folder, 0

    def say(self, text):
        self.count += 1
        script, out = self.folder / f"line{self.count}.txt", self.folder / f"line{self.count}.wav"
        script.write_text(text, encoding="utf-8")
        if sys.platform == "darwin":
            out = out.with_suffix(".aiff")
            subprocess.run(["say", "-v", "Fred", "-r", str(round(175 * self.speed)), "-o", str(out), "-f", str(script)], capture_output=True)
        elif sys.platform == "win32":
            code = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                    "$s.Rate = [int]$env:JL_RATE; $s.SetOutputToWaveFile($env:JL_OUT); "
                    "$s.Speak([IO.File]::ReadAllText($env:JL_TEXT)); $s.Dispose()")
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", code], capture_output=True,
                           env=dict(os.environ, JL_TEXT=str(script), JL_OUT=str(out), JL_RATE=str(round((self.speed - 1) * 10))))
        else:
            run(["-v", "error", "-f", "lavfi", "-i", f"flite=textfile={script.name}:voice=kal16", "-af", f"atempo={self.speed}", "-y", out.name], cwd=self.folder)
        if not out.is_file() or out.stat().st_size < 1000:
            raise Problem("This computer has no voice to read the script. Use a recording of it instead, as \"voice_file\".")
        return trim(read_sound(out))


def trim(x):
    """Cuts silence from both ends and evens out the loudness."""
    level = np.abs(x).max(0)
    loud = np.flatnonzero(level > max(0.01, level.max() * 0.02))
    if not len(loud):
        return x
    x = x[:, max(0, loud[0] - RATE // 50):loud[-1] + RATE // 12].copy()
    ramp = min(RATE // 100, x.shape[1] // 2)
    x[:, :ramp] *= np.linspace(0, 1, ramp, dtype=np.float32)
    x[:, x.shape[1] - ramp:] *= np.linspace(1, 0, ramp, dtype=np.float32)
    rms = np.sqrt((x ** 2).mean())
    return x * min(0.12 / max(rms, 1e-6), 0.95 / max(np.abs(x).max(), 1e-6))


# ---- Timing ----

class Timeline:
    def __init__(self, slots, fade):
        self.edges = [0.0]
        for s in slots:
            self.edges.append(self.edges[-1] + s)
        self.fade, self.count, self.total = fade, len(slots), self.edges[-1]

    def half(self, j):
        if self.fade <= 0 or not 0 < j < self.count:
            return 0.0
        e = self.edges
        return min(self.fade / 2, (e[j] - e[j - 1]) / 2, (e[j + 1] - e[j]) / 2)

    def visible(self, i):
        return self.edges[i] - self.half(i), self.edges[i + 1] + self.half(i + 1)

    def at(self, t):
        """(shot, next shot or None, how far the change between them has got)"""
        i = next((k for k in range(self.count) if t < self.edges[k + 1]), self.count - 1)
        for j in (i, i + 1):
            h = self.half(j)
            if h and abs(t - self.edges[j]) < h:
                return j - 1, j, smooth((t - self.edges[j] + h) / (2 * h))
        return i, None, 0.0


def slots_for(plan, lines, recording):
    m, shots = MOTIONS[plan["motion"]], plan["shots"]
    fade = 0.0 if plan["transition"] == "cut" else m["fade"]
    least, slots, starts = max(1.2, fade + 0.6), [], []
    for i, (s, line) in enumerate(zip(shots, lines)):
        slot, lead = 0.0, 0.4 if i == 0 else 0.25 + fade / 4
        if line is not None:
            slot = lead + line.shape[1] / RATE + 0.45
        elif not s["clip"]:
            slot = m["hold"]
        if s["clip"]:
            slot = max(slot, s["length"] - fade)
        slot = max(slot, s["seconds"] or 0) if not s["clip"] and s.get("seconds") else slot
        slots.append(max(least, slot) + (0.8 if i == len(shots) - 1 and line is not None else 0))
        starts.append(lead)
    if recording is not None:  # the photos share the recording's time; clips keep theirs
        need = recording.shape[1] / RATE + 0.8
        free = [i for i, s in enumerate(shots) if not s["clip"]]
        if free:
            rest = need - sum(slots[i] for i in range(len(slots)) if i not in free)
            share = sum(shots[i].get("seconds") or 1 for i in free)
            for i in free:
                slots[i] = max(least, rest * (shots[i].get("seconds") or 1) / share)
        slots[-1] += max(0, need - sum(slots))
    return slots, starts, fade


# ---- Pictures ----

class Photo:
    def __init__(self, image, move, frame, seconds, m):
        w, h = image.size
        self.frame, self.ease = frame, m["ease"]
        k = min(1, max(frame[0] / w, frame[1] / h) * max(m["zoom"], 1.08) * 1.1)
        if k < 1:
            image = image.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
        self.image, (w, h) = image, image.size
        aspect = frame[0] / frame[1]
        self.base = (h * aspect, h) if w / h > aspect else (w, w / aspect)
        self.a, self.b = self.path(move, seconds, m)

    def path(self, move, seconds, m):
        """The camera's first and last state: (zoom, x, y)."""
        (w, h), (bw, bh), frame = self.image.size, self.base, self.frame
        span = max(0, min(m["zoom"] - 1, m["zoom_rate"] * seconds))
        end, centre = 1 + span, (1, 0.5, 0.5)
        if move == "zoomIn":
            return centre, (end, 0.5, 0.45)
        if move == "zoomOut":
            return (end, 0.5, 0.45), centre
        if move == "still":
            return centre, (1 + min(0.02, span), 0.5, 0.5)
        side = move in ("panLeft", "panRight")
        whole, part, view = (w, bw, frame[0]) if side else (h, bh, frame[1])
        roomy = 1 - part / whole > 0.08
        z0 = 1 if roomy else max(end, 1.08)
        z1 = 1 + span * 0.4 if roomy else z0
        window = part / max(z0, z1)
        room = whole - window
        p = min(m["pan"], m["pan_speed"] * max(seconds, 0.1) * window / room) if room > 0.5 else 0
        near, far = ((z0, 0.5 - p / 2, 0.5), (z1, 0.5 + p / 2, 0.5)) if side else ((z0, 0.5, 0.5 + p / 2), (z1, 0.5, 0.5 - p / 2))
        return (near, far) if move in ("panRight", "panUp") else (far, near)

    def draw(self, u):
        e = (1 - self.ease) * u + self.ease * smooth(u)
        z, x, y = (a + (b - a) * e for a, b in zip(self.a, self.b))
        (w, h), bw, bh = self.image.size, self.base[0] / max(1, z), self.base[1] / max(1, z)
        left, top = max(0, x * (w - bw)), max(0, y * (h - bh))
        return np.asarray(self.image.resize(self.frame, Image.BILINEAR, box=(left, top, min(w, left + bw), min(h, top + bh))))

    def close(self):
        self.image = None


class Clip:
    def __init__(self, shot, frame):
        self.frame, self.last, self.size = frame, None, frame[0] * frame[1] * 3
        fit = f"fps={FPS},scale={frame[0]}:{frame[1]}:force_original_aspect_ratio=increase,crop={frame[0]}:{frame[1]},setsar=1"
        self.pipe = subprocess.Popen([ffmpeg(), "-v", "error", "-nostdin", "-ss", str(shot["start"]), "-t", str(shot["length"]), "-i", str(shot["path"]),
                                      "-an", "-vf", fit, "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def draw(self, u):
        data = self.pipe.stdout.read(self.size) if self.pipe else b""
        if len(data) == self.size:
            self.last = np.frombuffer(data, np.uint8).reshape(self.frame[1], self.frame[0], 3)
        if self.last is None:
            raise Problem("A video clip has no picture at the part chosen for it.")
        return self.last

    def close(self):
        if self.pipe:
            self.pipe.stdout.close()
            self.pipe.kill()
            self.pipe.wait()
            self.pipe = None


def auto_moves(shots, sizes, frame):
    """Wide photos pan, tall ones tilt, the rest zoom, taking turns."""
    turns, out = {"w": 0, "t": 0, "z": 0}, []
    pairs = {"w": ("panRight", "panLeft"), "t": ("panUp", "panDown"), "z": ("zoomIn", "zoomOut")}
    for s, size in zip(shots, sizes):
        move = s["move"]
        if move == "auto" and size:
            r = (size[0] / size[1]) / (frame[0] / frame[1])
            kind = "w" if r > 1.25 else "t" if r < 0.8 else "z"
            move = pairs[kind][turns[kind] % 2]
            turns[kind] += 1
        out.append(move)
    return out


LIN = np.array([(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in np.arange(256) / 255], np.float32)
ENC = np.array([round(255 * (v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)) for v in np.arange(4097) / 4096], np.uint8)


def enlarge(a, k):
    h, w = a.shape[:2]
    dx, dy = w * (1 - 1 / k) / 2, h * (1 - 1 / k) / 2
    return np.asarray(Image.fromarray(a).resize((w, h), Image.BILINEAR, box=(dx, dy, w - dx, h - dy)))


def change(kind, a, b, p):
    """One frame of the change from shot a to shot b. Light is mixed the way eyes see it."""
    h, w = a.shape[:2]
    if kind == "slide":
        x = min(w, round(w * p))
        return np.concatenate([a[:, x:], b[:, :x]], 1)
    if kind == "fadeBlack":
        x = LIN[a] * (1 - 2 * p) if p < 0.5 else LIN[b] * (2 * p - 1)
    elif kind == "wipe":
        e = -0.15 + p * 1.3
        u = np.clip(((np.arange(w, dtype=np.float32) + 0.5) / w - e + 0.075) / 0.15, 0, 1)
        k = (u * u * (3 - 2 * u))[None, :, None]
        x = LIN[a] * k + LIN[b] * (1 - k)
    else:
        if kind == "zoom":
            a, b = enlarge(a, 1 + 0.35 * p), enlarge(b, 1.25 - 0.25 * p)
        x = LIN[a] * (1 - p) + LIN[b] * p
        if kind == "flash":
            x = np.minimum(x * 2 ** (2.2 * np.sin(np.pi * p)), 1)
    return ENC[(x * 4096).astype(np.int32)]


class Layer:
    """Words laid over the picture, kept only where there's something to draw."""

    def __init__(self, image, start, stop, fade_in=0.0, fade_out=0.0, rise=0.0):
        self.box = image.getbbox() or (0, 0, 1, 1)
        a = np.asarray(image.crop(self.box), np.float32)
        self.alpha, self.color = a[..., 3:] / 255, a[..., :3]
        self.start, self.stop, self.fade_in, self.fade_out, self.rise = start, stop, fade_in, fade_out, rise * image.height

    def put(self, frame, t):
        if not self.start <= t <= self.stop:
            return
        k = smooth((t - self.start) / self.fade_in) if self.fade_in else 1.0
        drop = round(self.rise * (1 - k))
        if self.fade_out:
            k = min(k, smooth((self.stop - t) / self.fade_out))
        x0, y0, x1, y1 = self.box
        y0, y1 = y0 + drop, min(y1 + drop, frame.shape[0])
        part, alpha = frame[y0:y1, x0:x1], self.alpha[:y1 - y0] * k
        part[:] = (part * (1 - alpha) + self.color[:y1 - y0] * alpha + 0.5).astype(np.uint8)


# ---- Sound ----

def mix(plan, total, spoken):
    """The voice, with music that dips while someone talks."""
    n = round(total * RATE)
    out = np.zeros((2, n), np.float32)
    for start, x in spoken:
        a = round(start * RATE)
        x = x[:, :max(0, n - a)]
        out[:, a:a + x.shape[1]] += x
    if plan["music_file"] or plan["music"] != "none":
        if plan["music_file"]:
            song = read_sound(plan["music_file"])
            song *= 0.5 / max(float(np.abs(song).max()), 1e-6)
            song = np.tile(song, (1, -(-n // song.shape[1])))[:, :n]
        else:
            song = music.compose(plan["music"], total)[:, :n]
        clear = 0.06 + 0.54 * plan["music_volume"]
        step = RATE // 100
        env = np.full(n // step + 2, 1.0, np.float32)
        for start, x in spoken:
            loud = np.abs(x).max(0)
            for a, b in spans(loud, step):
                env[max(0, int((start - 0.1) * 100) + a):int((start + 0.25) * 100) + b] = 0
        k = np.hanning(37)
        env = np.convolve(np.pad(env, 18, mode="edge"), k / k.sum(), "valid")
        gain = clear * (0.3 + 0.7 * np.interp(np.arange(n) / step, np.arange(len(env)), env)).astype(np.float32)
        out[:, :song.shape[1]] += song * gain[:song.shape[1]]
    fade = min(RATE // 2, n)
    out[:, n - fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
    return out * min(1, 0.97 / max(float(np.abs(out).max()), 1e-6))


def spans(level, step):
    """When someone is talking, in hundredths of a second. Gaps under 0.6 s count as talking."""
    m = len(level) // step
    on = np.flatnonzero(level[:m * step].reshape(m, step).max(1) > max(0.02, float(level.max()) * 0.1))
    out = []
    for k in on:
        if out and k - out[-1][1] < 60:
            out[-1][1] = int(k) + 1
        else:
            out.append([int(k), int(k) + 1])
    return out


# ---- Making it ----

def stamp(t, mark=","):
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}{mark}{ms % 1000:03}"


def captions(plan, spoken):
    out = []
    for (start, x), text in zip(spoken, [s["say"] for s in plan["shots"] if s["say"]]):
        parts = words_in(text)
        size, t, length = sum(map(len, parts)), start, x.shape[1] / RATE
        for part in parts:
            end = t + length * len(part) / size
            out.append(f"{len(out) + 1}\n{stamp(t)} --> {stamp(end)}\n{part}\n")
            t = end
    return "\n".join(out)


def words_in(text, most=60):
    """Caption lines, one sentence at a time, split evenly so no word is left alone on screen."""
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+", " ".join(text.split())):
        lines = textwrap.wrap(sentence, most, break_long_words=False, break_on_hyphens=False)
        width = most
        while len(lines) > 1 and width > 10:
            width -= 1
            tighter = textwrap.wrap(sentence, width, break_long_words=False, break_on_hyphens=False)
            if len(tighter) > len(lines):
                break
            lines = tighter
        out += lines
    return out


def make(plan_path, output, draft=False, timeline_only=False):
    plan = load_plan(plan_path)
    shots, frame = plan["shots"], SIZES[plan["format"]]
    if draft:
        frame = tuple(v // 3 // 2 * 2 for v in frame)
    m = MOTIONS[plan["motion"]]
    sizes, note = [], None
    for s in shots:
        s.setdefault("seconds", None)
        if s["clip"]:
            left = clip_seconds(s["path"]) - s["start"]
            if left < 0.5:
                raise Problem(f"{s['path'].name} is too short to start at {s['start']:g} seconds.")
            s["length"] = min(left, s["seconds"] or 12)
            sizes.append(None)
        else:
            image = open_photo(s["path"])
            sizes.append(image.size)
            if min(image.size) < 700 and not note:
                note = f"{s['path'].name} is small ({image.width} x {image.height}), so it may look soft."
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        voice = Voice(plan["voice_speed"], folder) if any(s["say"] for s in shots) else None
        lines = [voice.say(s["say"]) if s["say"] else None for s in shots]
        recording = trim(read_sound(plan["voice_file"])) if plan["voice_file"] else None
        slots, leads, fade = slots_for(plan, lines, recording)
        card = words.card(plan["agent"], open_photo(plan["agent"]["photo"]) if plan["agent"]["photo"] else None, plan["brand"], plan["font"], frame)
        time = Timeline(slots + ([END_CARD] if card else []), fade)
        if time.total > MAX_SECONDS:
            raise Problem(f"That would run {time.total / 60:.0f} minutes. The most is {MAX_SECONDS // 60}: use fewer photos or shorter lines.")
        spoken = [(time.edges[i] + leads[i], x) for i, x in enumerate(lines) if x is not None]
        moves = auto_moves(shots, sizes, frame)
        for i, s in enumerate(shots):
            print(f"{stamp(time.edges[i], '.')[3:-2]}  {s['path'].name}  [{'clip' if s['clip'] else moves[i]}]{'  ' + s['say'] if s['say'] else ''}")
        if card:
            print(f"{stamp(time.edges[-2], '.')[3:-2]}  Agent card")
        print(f"Length: {time.total:.1f} seconds, {frame[0]} x {frame[1]}")
        if voice:
            print("Voice: the computer's basic voice, reading the script")
        if note:
            print(f"Note: {note}")
        if timeline_only:
            return
        output = Path(output)
        if output.suffix.lower() != ".mp4":
            raise Problem("The video's name needs to end in .mp4.")
        output.parent.mkdir(parents=True, exist_ok=True)
        if recording is not None:
            spoken = [(0.0, recording)]
        layers = []
        title = words.title(plan["listing"], plan["brand"], plan["font"], frame)
        if title:
            end = time.edges[1] - time.half(1) if time.count > 1 else time.total
            layers.append(Layer(title, 0.35, min(max(end, 3.5), 7, time.edges[len(shots)] - time.half(len(shots)) if card else time.total), 0.7, 0.5, 0.015))
        if card:
            layers.append(Layer(card, time.edges[-2] + 0.1, time.total + 1, 0.8, 0, 0.02))
        layers.append(Layer(words.tag(frame), 0, time.total + 1))
        render(plan, shots, moves, frame, m, time, layers, bool(card), spoken, folder, output, draft)
        if voice:
            output.with_suffix(".srt").write_text(captions(plan, spoken), encoding="utf-8")
            print(f"Captions: {output.with_suffix('.srt')}")
    print(f"Video: {output.resolve()} ({output.stat().st_size / 1e6:.1f} MB)")


def render(plan, shots, moves, frame, m, time, layers, has_card, spoken, folder, output, draft):
    sound = []
    if spoken or plan["music_file"] or plan["music"] != "none":
        (folder / "sound.f32").write_bytes(mix(plan, time.total, spoken).T.astype("<f4").tobytes())
        sound = ["-f", "f32le", "-ar", RATE, "-ac", 2, "-i", folder / "sound.f32"]
    part = output.with_name(output.stem + ".part.mp4")
    args = [ffmpeg(), "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{frame[0]}x{frame[1]}", "-r", FPS, "-i", "-", *sound,
            "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "ultrafast" if draft else "fast", "-crf", 24 if draft else 19,
            "-maxrate", "14M", "-bufsize", "28M", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            *(["-c:a", "aac", "-b:a", "192k"] if sound else []), "-movflags", "+faststart", part]

    def open_shot(i):
        if i == len(shots):
            back = words.backdrop(first_picture(shots[0], frame), plan["brand"], frame)
            return Photo(back, "zoomIn", frame, END_CARD, dict(m, zoom=1.05, zoom_rate=1))
        if shots[i]["clip"]:
            return Clip(shots[i], frame)
        a, b = time.visible(i)
        return Photo(open_photo(shots[i]["path"]), moves[i], frame, b - a, m)

    ready, frames = {}, max(1, round(time.total * FPS))
    with open(folder / "log.txt", "w+b") as log:
        out = subprocess.Popen(list(map(str, args)), stdin=subprocess.PIPE, stderr=log)
        try:
            for f in range(frames):
                t = f / FPS
                i, j, p = time.at(t)
                for k in [k for k in ready if k < i]:
                    ready.pop(k).close()
                pictures = []
                for k in [i] if j is None else [i, j]:
                    if k not in ready:
                        ready[k] = open_shot(k)
                    a, b = time.visible(k)
                    pictures.append(ready[k].draw(min(max((t - a) / (b - a), 0), 1)))
                if j is None:
                    picture = pictures[0].copy()
                else:
                    kind = "crossfade" if j == len(shots) and has_card else MIX[(j - 1) % len(MIX)] if plan["transition"] == "mix" else plan["transition"]
                    picture = change(kind, *pictures, p).copy()
                for layer in layers:
                    layer.put(picture, t)
                out.stdin.write(picture.tobytes())
                if f and f % (FPS * 10) == 0:
                    print(f"... {100 * f // frames}%", flush=True)
            out.stdin.close()
            code = out.wait()
        except (BrokenPipeError, OSError):
            code = out.wait() or 1
        except BaseException:
            out.kill()
            out.wait()
            part.unlink(missing_ok=True)
            raise
        finally:
            for r in ready.values():
                r.close()
        if code:
            part.unlink(missing_ok=True)
            log.seek(0)
            raise Problem("ffmpeg couldn't write the video: " + log.read().decode("utf-8", "replace").strip()[-300:])
    os.replace(part, output)


def first_picture(shot, frame):
    if not shot["clip"]:
        return open_photo(shot["path"])
    clip = Clip(shot, frame)
    try:
        return Image.fromarray(clip.draw(0))
    finally:
        clip.close()


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Makes a property video from photos and clips.")
    p.add_argument("plan")
    p.add_argument("output", nargs="?")
    p.add_argument("--draft", action="store_true", help="a third of the size, to check quickly")
    p.add_argument("--timeline", action="store_true", help="only print when each shot is on screen")
    a = p.parse_args()
    if not a.output and not a.timeline:
        p.error("say where to save the video, for example video.mp4")
    try:
        make(a.plan, a.output, a.draft, a.timeline)
    except Problem as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
