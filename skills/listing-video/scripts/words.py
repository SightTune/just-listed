"""The words on the video: listing title, agent end card and the small tag."""
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
FONTS = {"modern": "inter", "classic": "source-serif-4", "elegant": "bodoni-moda", "geometric": "jost"}


def font(style, size, weight):
    f = ImageFont.truetype(str(HERE / "fonts" / f"{FONTS[style]}.ttf"), max(8, round(size)))
    f.set_variation_by_axes([weight if a["name"] in (b"Weight", "Weight") else a["default"] for a in f.get_variation_axes()])
    return f


def rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def ink(hex_color):
    r, g, b = rgb(hex_color)
    return (255, 255, 255) if (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 < 0.6 else (26, 26, 26)


def price(raw):
    digits = re.sub(r"[\s,$]", "", raw)
    return f"${int(digits):,}" if digits.isascii() and digits.isdigit() else raw


def facts(listing):
    out = []
    for key, one, many in [("beds", "bed", "beds"), ("baths", "bath", "baths")]:
        v = listing.get(key, "")
        if v:
            out.append(f"{v} {one if v == '1' else many}" if re.fullmatch(r"[\d.]+", v) else v)
    area = listing.get("sqft", "")
    if area:
        d = area.replace(",", "")
        out.append(f"{int(d):,} sq ft" if d.isascii() and d.isdigit() else area)
    return " · ".join(out)


def wrap(text, f, width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if f.getlength(trial) <= width:
            line = trial
            continue
        if line:
            lines.append(line)
        while f.getlength(word) > width and len(word) > 1:
            n = len(word)
            while n > 1 and f.getlength(word[:n]) > width:
                n -= 1
            lines.append(word[:n])
            word = word[n:]
        line = word
    return lines + ([line] if line else [])


class Column:
    """Pieces stacked top to bottom, drawn onto a see-through layer the size of the video."""

    def __init__(self, size, width, center):
        self.size, self.width, self.center, self.items = size, width, center, []

    def text(self, value, f, color, gap):
        if value:
            lines, step = wrap(value, f, self.width), f.size * 1.2
            self.items.append((gap, len(lines) * step, lambda c, d, y: [self._line(c, d, s, f, color, y + i * step) for i, s in enumerate(lines)]))

    def _x(self, w):
        return (self.size[0] - w) / 2 if self.center else self.size[0] * (0.075 if self.size[1] > self.size[0] else 0.06)

    def _line(self, canvas, shade, s, f, color, y):
        x = self._x(f.getlength(s))
        ImageDraw.Draw(shade).text((x, y + f.size * 0.04), s, font=f, fill=(0, 0, 0, 120))
        ImageDraw.Draw(canvas).text((x, y), s, font=f, fill=color)

    def pill(self, value, f, fill, color, gap, spread=0.0):
        if not value:
            return
        while f.size > 10 and sum(f.getlength(c) + spread * f.size for c in value) + 1.8 * f.size > self.width:
            f = f.font_variant(size=f.size - 1)
        kern = spread * f.size
        w = (sum(f.getlength(c) + kern for c in value) - kern if kern else f.getlength(value)) + 1.8 * f.size
        h = f.size * 2.1

        def draw(canvas, shade, y):
            d, x = ImageDraw.Draw(canvas), self._x(w)
            d.rounded_rectangle((x, y, x + w, y + h), h / 2, fill=fill)
            x += 0.9 * f.size
            for part in (value if kern else [value]):
                d.text((x, y + h / 2), part, font=f, fill=color, anchor="lm")
                x += f.getlength(part) + kern
        self.items.append((gap, h, draw))

    def photo(self, image, diameter):
        def draw(canvas, shade, y):
            big = diameter * 2
            mask = Image.new("L", (big, big), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
            face = ImageOps.fit(image, (diameter, diameter), Image.LANCZOS, centering=(0.5, 0.25))
            canvas.paste(face, (round(self._x(diameter)), round(y)), mask.resize((diameter, diameter), Image.LANCZOS))
        self.items.append((0, diameter, draw))

    @property
    def height(self):
        return sum((g if i else 0) + h for i, (g, h, _) in enumerate(self.items))

    def draw(self, canvas, top):
        shade, y = Image.new("RGBA", self.size, (0, 0, 0, 0)), top
        front = Image.new("RGBA", self.size, (0, 0, 0, 0))
        for i, (gap, h, paint) in enumerate(self.items):
            y += gap if i else 0
            paint(front, shade, y)
            y += h
        canvas.alpha_composite(shade.filter(ImageFilter.GaussianBlur(min(self.size) * 0.006)))
        canvas.alpha_composite(front)
        return canvas


def title(listing, brand, style, size):
    w, h = size
    u, tall = min(size), h > w
    col = Column(size, w * (0.80 if tall else 0.62), False)
    col.pill(listing.get("headline", "").upper(), font(style, 0.027 * u, 700), rgb(brand), ink(brand), 0, 0.10)
    soft = (255, 255, 255, 222)
    col.text(listing.get("address", ""), font(style, 0.066 * u, 700), "white", 0.024 * u)
    col.text(listing.get("city", ""), font(style, 0.036 * u, 500), soft, 0.006 * u)
    col.text(price(listing.get("price", "")), font(style, 0.054 * u, 600), "white", 0.030 * u)
    col.text(facts(listing), font(style, 0.034 * u, 400), soft, 0.008 * u)
    if not col.items:
        return None
    top = h * (0.79 if tall else 0.90) - col.height
    y0 = max(0, int(top - 0.22 * u))
    ramp = Image.new("L", (1, h), 0)
    for y in range(y0, h):
        p = (y - y0) / max(1, h - y0)
        ramp.putpixel((0, y), round(255 * (0.42 * p / 0.35 if p < 0.35 else 0.42 + 0.24 * (p - 0.35) / 0.65)))
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    canvas.putalpha(ramp.resize(size))
    return col.draw(canvas, top)


def phone(raw):
    d = re.sub(r"\D", "", raw)
    d = d[1:] if len(d) == 11 and d[0] == "1" else d
    return f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 and re.fullmatch(r"[\d ()\-.+]+", raw) else raw


def card(agent, face, brand, style, size):
    w, h = size
    u, tall = min(size), h > w
    col = Column(size, w * 0.84, True)
    if face:
        col.photo(face, round(u * (0.34 if tall else 0.26)))
    soft = (255, 255, 255, 220)
    col.text(agent.get("name", ""), font(style, 0.070 * u, 700), "white", 0.050 * u)
    col.text(agent.get("brokerage", ""), font(style, 0.040 * u, 400), soft, 0.012 * u)
    col.pill(phone(agent.get("phone", "")), font(style, 0.046 * u, 600), (255, 255, 255), rgb(brand) if ink(brand)[0] == 255 else (31, 31, 31), 0.050 * u)
    col.text(agent.get("email", ""), font(style, 0.034 * u, 400), soft, 0.036 * u)
    col.text(re.sub(r"^(https?://)?(www\.)?|/+$", "", agent.get("website", ""), flags=re.I), font(style, 0.034 * u, 400), soft, 0.012 * u)
    col.text(agent.get("license", ""), font(style, 0.029 * u, 400), soft, 0.030 * u)
    if not col.items:
        return None
    return col.draw(Image.new("RGBA", size, (0, 0, 0, 0)), h * (0.46 if tall else 0.50) - col.height / 2)


def backdrop(first, brand, size):
    """The end card's background: the first photo, blurred, darkened and washed with the brand color."""
    small = ImageOps.fit(first, (max(2, size[0] // 8), max(2, size[1] // 8)), Image.LANCZOS).filter(ImageFilter.GaussianBlur(min(size) * 0.004))
    dark = Image.blend(small, Image.new("RGB", small.size, (0, 0, 0)), 0.40)
    return Image.blend(dark, Image.new("RGB", small.size, rgb(brand)), 0.42).resize(size, Image.BICUBIC)


def tag(size):
    u, tall = min(size), size[1] > size[0]
    f = font("modern", 0.024 * u, 600)
    text, h = "Made with Just Listed", round(f.size * 2)
    pad, side = round(0.2 * h), h - 2 * round(0.2 * h)
    w = round(pad + side + 0.3 * f.size + f.getlength(text) + 0.5 * h)
    x, y = round(size[0] - 0.04 * u - w), round(0.065 * size[1] if tall else 0.04 * u)
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle((x, y, x + w, y + h), h / 2, fill=(0, 0, 0, 115))
    mark = Image.open(HERE / "tag-icon.png").convert("RGBA").resize((side, side), Image.LANCZOS)
    mask = Image.new("L", (side * 4, side * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, side * 4 - 1, side * 4 - 1), side * 0.9, fill=255)
    canvas.paste(mark, (x + pad, y + pad), mask.resize((side, side), Image.LANCZOS))
    d.text((x + pad + side + 0.3 * f.size, y + h / 2), text, font=f, fill="white", anchor="lm")
    return canvas
