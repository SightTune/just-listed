import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "listing-video" / "scripts" / "make_video.py"
sys.path.insert(0, str(SCRIPT.parent))
import make_video as mv  # noqa: E402
import music  # noqa: E402
import words  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for name, size in [("wide.jpg", (1500, 900)), ("tall.jpg", (800, 1500)), ("see through.png", (900, 900))]:
            mode = "RGBA" if name.endswith("png") else "RGB"
            Image.effect_noise(size, 60).convert(mode).save(self.dir / name)

    def tearDown(self):
        self.tmp.cleanup()

    def plan(self, **settings):
        path = self.dir / "plan.json"
        path.write_text(json.dumps({"shots": ["wide.jpg"], **settings}), encoding="utf-8")
        return path

    def run_script(self, *args):
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, env=env, cwd=self.dir)


class Plans(Case):
    def refuse(self, says, **settings):
        with self.assertRaises(mv.Problem) as e:
            mv.load_plan(self.plan(**settings))
        self.assertIn(says, str(e.exception))

    def test_plain_words_for_bad_plans(self):
        self.refuse("at least one", shots=[])
        self.refuse("Can't find the file nope.jpg", shots=["nope.jpg"])
        self.refuse("doesn't know: musik", musik="warm")
        self.refuse("doesn't know: voice", voice="af_heart")
        self.refuse('"music" can be', music="jazz")
        self.refuse('"format" can be', format=["reel"])
        self.refuse("color like", brand="blue")
        self.refuse('"music_volume" is a number', music_volume="loud")
        self.refuse('"voice_speed" is a number', voice_speed=float("nan"))
        self.refuse('"move" can be', shots=[{"file": "wide.jpg", "move": "spin"}])
        self.refuse("The most is 60", shots=["wide.jpg"] * 61)
        self.refuse("not both", voice_file="wide.jpg", shots=[{"file": "wide.jpg", "say": "Hi"}])

    def test_script_never_shows_a_traceback(self):
        (self.dir / "broken.jpg").write_bytes(b"not a photo")
        (self.dir / "broken.mp4").write_bytes(b"not a clip")
        (self.dir / "bad.json").write_text("{", encoding="utf-8")
        for args in ([self.dir / "bad.json", "a.mp4"], [self.dir / "gone.json", "a.mp4"], [self.plan(), "a.gif"],
                     [self.plan(shots=["broken.jpg"]), "a.mp4"], [self.plan(shots=["broken.mp4"]), "a.mp4"],
                     [self.plan(voice_file="broken.mp4"), "a.mp4"]):
            r = self.run_script(*args)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertNotIn(b"Traceback", r.stderr)


class Timing(Case):
    def test_shot_lasts_as_long_as_its_line(self):
        plan = mv.load_plan(self.plan(shots=[{"file": "wide.jpg", "say": "x"}, "tall.jpg"]))
        line = np.zeros((2, mv.RATE * 5), np.float32)
        slots, leads, _ = mv.slots_for(plan, [line, None], None)
        self.assertGreaterEqual(slots[0], leads[0] + 5)
        self.assertAlmostEqual(slots[1], mv.MOTIONS["standard"]["hold"])

    def test_photos_cover_the_recording(self):
        plan = mv.load_plan(self.plan(shots=["wide.jpg", {"file": "tall.jpg", "seconds": 3}]))
        slots, _, _ = mv.slots_for(plan, [None, None], np.zeros((2, mv.RATE * 20), np.float32))
        self.assertAlmostEqual(sum(slots), 20.8)
        self.assertAlmostEqual(slots[1], slots[0] * 3)

    def test_every_moment_has_a_shot(self):
        line = mv.Timeline([2, 1.2, 4], 0.6)
        for t in np.arange(0, line.total + 0.1, 1 / 30):
            i, j, p = line.at(float(t))
            self.assertTrue(0 <= i < 3 and (j is None or j == i + 1) and 0 <= p <= 1)

    def test_crop_stays_inside_the_photo(self):
        for size in [(1500, 900), (800, 1500), (900, 900), (5000, 400), (200, 200)]:
            for move in mv.MOVES[1:]:
                for frame in mv.SIZES.values():
                    small = tuple(v // 6 for v in frame)
                    p = mv.Photo(Image.new("RGB", size), move, small, 4, mv.MOTIONS["energetic"])
                    for u in (0, 0.5, 1):
                        self.assertEqual(p.draw(u).shape, (small[1], small[0], 3))


class Pieces(unittest.TestCase):
    def test_music(self):
        for name in music.CHOICES:
            x = music.compose(name, 9)
            self.assertEqual(x.shape, (2, 9 * music.RATE))
            self.assertTrue(np.isfinite(x).all() and 0.6 < np.abs(x).max() <= 0.71, name)

    def test_words(self):
        self.assertEqual(words.price("1250000"), "$1,250,000")
        self.assertEqual(words.price("From $2,400/mo"), "From $2,400/mo")
        self.assertEqual(words.phone("505-555-0142"), "(505) 555-0142")
        self.assertEqual(words.facts({"beds": "1", "baths": "2.5", "sqft": "900"}), "1 bed · 2.5 baths · 900 sq ft")
        long = {"headline": "Open house " * 8, "address": "W" * 90, "city": "Cañon & <City> “x”", "price": "½ ²"}
        for style in words.FONTS:
            for size in mv.SIZES.values():
                self.assertEqual(words.title(long, "#ffffff", style, size).size, size)
        self.assertIsNone(words.title({}, "#000000", "modern", (300, 300)))
        self.assertIsNone(words.card({}, None, "#000000", "modern", (300, 300)))

    def test_captions_keep_every_word(self):
        text = "Welcome home. This is a long line that has to be split in two so it can be read on a phone."
        self.assertEqual(" ".join(mv.words_in(text)), text)


class Videos(Case):
    def test_pasted_script_is_read_and_captioned(self):
        r = self.run_script(self.plan(shots=[{"file": "wide.jpg", "say": "Welcome to one Main Street."}, "tall.jpg"]), "a.mp4", "--draft")
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        self.assertIn("Welcome to one Main Street.", (self.dir / "a.srt").read_text(encoding="utf-8"))
        self.assertGreater(np.abs(mv.read_sound(self.dir / "a.mp4")).max(), 0.1)

    def test_draft_with_everything(self):
        subprocess.run([mv.ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=2:r=25", "-pix_fmt", "yuv420p", str(self.dir / "a clip.mp4")], check=True)
        subprocess.run([mv.ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", "sine=300:d=6", str(self.dir / "voice.wav")], check=True)
        plan = self.plan(format="landscape", transition="mix", music="warm", voice_file="voice.wav", listing={"address": "1 É Street", "price": 500000},
                         agent={"name": "Jo", "photo": "tall.jpg"}, shots=["wide.jpg", "a clip.mp4", "tall.jpg", "see through.png"])
        r = self.run_script(plan, "out é.mp4", "--draft")
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        info = subprocess.run([mv.ffmpeg(), "-i", str(self.dir / "out é.mp4")], capture_output=True).stderr.decode("utf-8", "replace")
        self.assertRegex(info, "Video: h264")
        self.assertRegex(info, "Audio: aac")
        length = float(re.search(r"Length: ([\d.]+)", r.stdout.decode("utf-8"))[1])
        self.assertAlmostEqual(mv.clip_seconds(self.dir / "out é.mp4"), length, delta=0.15)
        self.assertFalse(list(self.dir.glob("*.part.mp4")))


if __name__ == "__main__":
    unittest.main()
