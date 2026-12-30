"""BloodRewind launch / demo video (1920x1080 @ 60 fps) in the Bloodnotch launch-video style.

  intro (escaping blood rings, palette bar with falling drops, BLOODREWIND wordmark + tagline)
  -> live demo take (the REAL BloodRewind app recorded on the synthetic "work screens": it
     captures + OCRs Notes / Invoice / Terminal / Chat, then the real palette opens with
     Ctrl+Shift+Space, types "blue velvet" and shows ranked matches with thumbnails)
  -> stat cards (1.80 MB exe / 0.35 ms FTS5 count / 0 network / 14 of 14 tests)
  -> outro (drop emblem, BLOODREWIND, download CTA, repo URL)

Run:  python make_video.py                 renders audio + bloodrewind-demo.mp4
      python make_video.py --preview [t...]  writes work/preview_*.png stills only
      python make_video.py --url github.com/you/bloodrewind   overrides the outro URL
      python make_video.py --out name.mp4    writes <video folder>/name.mp4

The take is work/rec.mp4 (recorded by record_demo.ps1); work/events.json holds the action times
relative to the first scene becoming visible. REC_T0 (where scene 1 first appears inside rec.mp4)
is detected from the footage itself so the editor stays in sync after every re-record.
"""
import json, math, os, random, subprocess, sys, wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, "work")
W, H, FPS = 1920, 1080, 60

REPO_URL = "github.com/ahmed-dev25/bloodrewind"
VERSION = "v0.1.0"
QUERY = "blue velvet"

# ---- palette (matches the Bloodnote launch video / Bloodnotch Blood theme) --------------------
RED = (255, 58, 76)
RED2 = (255, 96, 110)
DEEP = (120, 10, 24)
CRIMSON = (190, 20, 40)
WHITE = (250, 240, 242)
MUTED = (196, 156, 164)
DIM = (150, 110, 120)
BG = (8, 3, 5)


def F(name, size):
    return ImageFont.truetype(os.path.join(r"C:\Windows\Fonts", name), size)


SB = lambda s: F("segoeuib.ttf", s)    # bold
SBL = lambda s: F("seguibl.ttf", s)    # black
SSB = lambda s: F("seguisb.ttf", s)    # semibold
SR = lambda s: F("segoeui.ttf", s)     # regular
SL = lambda s: F("segoeuil.ttf", s)    # light
MONO = lambda s: F("consola.ttf", s)
MONOB = lambda s: F("consolab.ttf", s)


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease_out(t):
    t = clamp(t); return 1 - (1 - t) ** 3


def ease_in_out(t):
    t = clamp(t); return 3 * t * t - 2 * t * t * t


def ease_back(t):
    t = clamp(t); c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def seg(t, a, b):
    return clamp((t - a) / (b - a))


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    t = clamp(t)
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


# ================================================================================================
# alignment / events
# ================================================================================================
def detect_rec_t0(path):
    """Time (in the 60 fps stream) of the first non-black frame = when scene 1 became visible.
    rec.mp4 starts on a black slate pre-roll, so this is the anchor for every overlay."""
    wd, hd = 96, 54
    p = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", path,
         "-vf", f"fps={FPS},scale={wd}:{hd},format=gray", "-f", "rawvideo", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    k = 0
    t0 = 0.0
    try:
        while k < FPS * 5:
            buf = p.stdout.read(wd * hd)
            if len(buf) < wd * hd:
                break
            if float(np.frombuffer(buf, np.uint8).mean()) > 8.0:
                t0 = k / FPS
                break
            k += 1
    finally:
        try:
            p.stdout.close(); p.kill(); p.wait()
        except Exception:
            pass
    return t0


def load_take():
    with open(os.path.join(WORK, "events.json"), encoding="utf-8-sig") as fh:
        doc = json.load(fh)
    ev = {}
    for e in doc["events"]:
        ev[e["label"]] = float(e["t"])
    rec_t0 = detect_rec_t0(os.path.join(WORK, "rec.mp4"))
    t1 = ev["scene:1"]
    rt = lambda label: ev[label] - t1           # seconds after scene 1 became visible
    a = {
        "rec_t0": rec_t0,
        "scene1": 0.0, "scene2": rt("scene:2"), "scene3": rt("scene:3"), "scene4": rt("scene:4"),
        "hotkey": rt("palette:open"), "palette_visible_logged": rt("palette:visible"),
        "type_start": rt("query:start"), "type_end": rt("query:end"),
        "results_logged": rt("results:shown"), "end": rt("take"),
    }
    # the palette really appears ~0.05-0.1 s after the hotkey; the full result list is complete
    # right after the last character of the query (search is live-as-you-type) - earlier than the
    # "results:shown" log line, which is written after a fixed 1.0 s hold.
    a["palette_shown"] = a["hotkey"] + 0.12
    a["results_shown"] = a["type_end"] + 0.12
    return a


AL = load_take()
REC_T0 = AL["rec_t0"]
S2, S3, S4 = AL["scene2"], AL["scene3"], AL["scene4"]
A_HOT = AL["hotkey"]
A_PAL = AL["palette_shown"]
A_TYPE0, A_TYPE1 = AL["type_start"], AL["type_end"]
A_RESULT = AL["results_logged"]
A_SHOWN = AL["results_shown"]
A_END = AL["end"]

# ---- timeline (seconds in the final video) ---------------------------------------------------
LIVE_START = 4.30
LIVE_LEN = 30.20                               # real demo (30 s) incl. a hold on the search results
CARDS_START = LIVE_START + LIVE_LEN            # 34.50
CARDS_LEN = 3.60
CARDS_END = CARDS_START + CARDS_LEN            # 38.10
DUR = CARDS_END + 4.55                         # 42.65


def T(rt):
    return LIVE_START + rt


# ================================================================================================
# background, vignette, embers
# ================================================================================================
def make_bg():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx, ny = xx / W, yy / H
    base = np.zeros((H, W, 3), np.float32)
    base[..., 0] = 7; base[..., 1] = 2; base[..., 2] = 4
    for (cx, cy, rad, col, strength) in [
        (0.78, 0.28, 0.62, (150, 8, 26), 0.90),
        (0.12, 0.92, 0.55, (70, 4, 14), 0.75),
        (0.55, 0.55, 0.85, (38, 2, 8), 0.65),
    ]:
        d = np.sqrt((nx - cx) ** 2 + ((ny - cy) * 0.85) ** 2) / rad
        g = np.clip(1 - d, 0, 1) ** 2.4
        for k in range(3):
            base[..., k] += col[k] * g * strength
    gx = (np.abs(((xx % 96) - 48)) < 1.0).astype(np.float32)
    gy = (np.abs(((yy % 96) - 48)) < 1.0).astype(np.float32)
    grid = np.clip(gx + gy, 0, 1) * 0.045
    base[..., 0] += 80 * grid; base[..., 1] += 12 * grid; base[..., 2] += 20 * grid
    scan = (np.sin(yy * math.pi / 3.0) * 0.5 + 0.5) * -0.035 + 1.0
    vg = 1.0 - 0.55 * (((nx - 0.5) * 2) ** 2 + ((ny - 0.5) * 2) ** 2) ** 1.2 * 0.55
    base *= (scan * vg)[..., None]
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")


BGIMG = make_bg()
BG_RGBA = BGIMG.convert("RGBA")
_vy, _vx = np.mgrid[0:H, 0:W].astype(np.float32)
_vn = ((_vx / W - 0.5) * 2) ** 2 + ((_vy / H - 0.5) * 2) ** 2
_valpha = np.clip((_vn - 0.55) * 120, 0, 110).astype(np.uint8)
VIGNETTE = Image.fromarray(np.dstack([np.zeros((H, W, 3), np.uint8), _valpha]), "RGBA")

random.seed(11)
EMBERS = [(random.random() * W, random.random() * H, 20 + random.random() * 56,
           random.random() * math.tau, 1.4 + random.random() * 3.2) for _ in range(92)]


def draw_embers(overlay, t):
    d = ImageDraw.Draw(overlay)
    for (x0, y0, spd, ph, sz) in EMBERS:
        y = (y0 - t * spd) % (H + 60) - 30
        x = x0 + math.sin(t * 0.9 + ph) * 20
        a = int(60 + 70 * (0.5 + 0.5 * math.sin(t * 2.2 + ph)))
        c = (255, int(40 + 60 * math.sin(ph) ** 2), int(50 + 40 * math.cos(ph) ** 2), a)
        d.ellipse((x - sz, y - sz, x + sz, y + sz), fill=c)


def text_glow(img, xy, s, font, fill=WHITE, glow=(255, 40, 60), radius=20, alpha=1.0, anchor="la"):
    """Glowing text composited through a small local patch (blurring a full 1080p layer is slow)."""
    if alpha <= 0.01:
        return
    bx0, by0, bx1, by1 = ImageDraw.Draw(img).textbbox(xy, s, font=font, anchor=anchor)
    pad = int(radius * 2.6) + 6
    x0 = max(0, int(bx0) - pad); y0 = max(0, int(by0) - pad)
    x1 = min(W, int(bx1) + pad); y1 = min(H, int(by1) + pad)
    pw, ph = x1 - x0, y1 - y0
    if pw <= 0 or ph <= 0:
        return
    ox, oy = xy[0] - x0, xy[1] - y0
    patch = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    ImageDraw.Draw(patch).text((ox, oy), s, font=font, fill=(glow[0], glow[1], glow[2], int(205 * alpha)), anchor=anchor)
    patch = patch.filter(ImageFilter.GaussianBlur(radius))
    ImageDraw.Draw(patch).text((ox, oy), s, font=font, fill=(fill[0], fill[1], fill[2], int(255 * alpha)), anchor=anchor)
    region = img.crop((x0, y0, x1, y1))
    region.alpha_composite(patch)
    img.paste(region, (x0, y0))


def rr(d, box, r, fill=None, outline=None, width=1):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def drop_icon(d, cx, cy, s, ink=RED, gloss=(255, 220, 224)):
    d.polygon([(cx, cy - 1.05 * s), (cx - 0.62 * s, cy + 0.18 * s), (cx + 0.62 * s, cy + 0.18 * s)], fill=ink)
    d.ellipse((cx - 0.66 * s, cy - 0.06 * s, cx + 0.66 * s, cy + 1.18 * s), fill=ink)
    d.ellipse((cx - 0.38 * s, cy + 0.16 * s, cx - 0.06 * s, cy + 0.58 * s), fill=gloss)


# ================================================================================================
# live footage reader
# ================================================================================================
class Live:
    def __init__(self, path):
        self.p = subprocess.Popen(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", path, "-vf", f"fps={FPS}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.idx = -1
        self.cur = None

    def frame(self, k):
        if k < 0:
            k = 0
        while self.idx < k:
            buf = self.p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3:
                break
            self.cur = Image.frombytes("RGB", (W, H), buf)
            self.idx += 1
        return self.cur

    def close(self):
        try:
            self.p.stdout.close(); self.p.kill()
        except Exception:
            pass


# ================================================================================================
# intro (0 .. LIVE_START)
# ================================================================================================
BAR_W, BAR_H = 720, 88


def frac(x):
    return x - math.floor(x)


def hash01(seed):
    v = math.sin(seed * 12.9898 + 78.233) * 43758.5453
    return frac(v)


def draw_intro_bar(img, t):
    """Stylised palette search bar: oxblood lacquer, rim, shimmering placeholder text with a
    blinking caret, pulsing REC dot and falling blood drops from its lip."""
    p = ease_out(seg(t, 0.10, 0.95))
    y0 = -(1 - p) * 160.0
    x0 = (W - BAR_W) / 2.0
    ph = BAR_H
    # soft crimson shadow under the bar
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle((x0 + 26, y0 + ph - 26, x0 + BAR_W - 26, y0 + ph + 22), radius=34, fill=(70, 6, 18, 185))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(24)))
    # body: vertical oxblood gradient, rounded at the bottom corners only
    grad = np.zeros((ph, BAR_W, 4), np.float32)
    top = np.array([62, 11, 21], np.float32); bot = np.array([14, 3, 7], np.float32)
    for yy in range(ph):
        k = (yy / (ph - 1)) ** 0.85
        col = top + (bot - top) * k
        if yy < 3:
            col = col + np.array([10, 4, 5], np.float32) * (1 - yy / 3.0)
        grad[yy, :, 0] = col[0]; grad[yy, :, 1] = col[1]; grad[yy, :, 2] = col[2]; grad[yy, :, 3] = 250
    grad_img = Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8), "RGBA")
    mask = Image.new("L", (BAR_W, ph), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, -80, BAR_W - 1, ph - 1), radius=28, fill=255)
    grad_img.putalpha(Image.composite(grad_img.getchannel("A"), Image.new("L", (BAR_W, ph), 0), mask))
    px, py = int(round(x0)), int(round(y0))
    img.alpha_composite(grad_img, (px, py))
    # rim (bottom + sides, open top edge) + inner glow line
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    rim_a = int(150 + 40 * (0.5 + 0.5 * math.sin(t * 1.8)))
    d.rounded_rectangle((px, py - 60, px + BAR_W - 1, py + ph - 1), radius=28, outline=(255, 84, 100, rim_a), width=2)
    d.rectangle((px - 2, py - 60, px + BAR_W + 2, py + 8), fill=(0, 0, 0, 0))
    d.rounded_rectangle((px + 3, py - 60, px + BAR_W - 4, py + ph - 4), radius=26, outline=(255, 120, 130, 24), width=2)
    img.alpha_composite(over)
    # contents: drop, shimmering placeholder, caret, REC marker
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    wd = ImageDraw.Draw(ov)
    drop_icon(wd, px + 52, py + 40, 17, ink=(255, 64, 84, 255), gloss=(255, 220, 224, 255))
    phrase = "Search everything you have seen..."
    f = SSB(27)
    cx = px + 88
    cy = py + 26
    for i, ch in enumerate(phrase):
        shim = 0.5 + 0.5 * math.sin(t * 2.2 - i * 0.42)
        ink = mix((226, 196, 204), (255, 70, 92), shim * 0.55)
        wd.text((cx, cy), ch, font=f, fill=ink + (255,))
        cx += f.getlength(ch)
    if (t * 2.4) % 1.0 < 0.55:
        wd.rectangle((cx + 4, cy + 2, cx + 7, cy + 36), fill=(255, 90, 108, 235))
    dot_a = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 5.0))
    rw = SB(21).getlength("REC")
    rx = px + BAR_W - 34 - (rw + 24)
    wd.ellipse((rx, py + 36, rx + 13, py + 49), fill=(255, 64, 84, int(255 * dot_a)))
    wd.text((rx + 23, py + 28), "REC", font=SB(21), fill=(255, 128, 140, 240))
    img.alpha_composite(ov)
    # falling blood drops from the lip
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    wd = ImageDraw.Draw(ov)
    lip = py + ph - 3
    for k in range(5):
        xk = x0 + 26 + hash01(k * 3.7 + 1.3) * (BAR_W - 52)
        r = 3.2 + 3.2 * hash01(k * 5.1 + 2.2)
        period = 2.9
        tau = (t + k * 0.83 + 0.4) % period
        hang = 0.55
        if tau < hang:
            grow = tau / hang
            rr_ = r * (0.35 + 0.62 * grow)
            wd.ellipse((xk - rr_, lip - rr_ * 0.5 - 1, xk + rr_, lip + rr_ * 1.5 - 1), fill=(232, 30, 52, 255))
        else:
            u = tau - hang
            vy0 = 26 + 40 * hash01(k * 7.3 + 0.5)
            y = lip + vy0 * u + 0.5 * 1500.0 * u * u
            if y < H:
                vy = vy0 + 1500.0 * u
                tail = min(64.0, 7.0 + vy * 0.075) + r * 1.6
                fade = clamp(1.0 - (y - lip) / 470.0, 0.0, 1.0)
                if fade > 0.03:
                    a = int(255 * min(1.0, fade * 1.35))
                    wd.line((xk, y - tail, xk, y - tail * 0.45), fill=(150, 14, 30, int(a * 0.85)), width=max(2, int(r * 0.9)))
                    wd.line((xk, y - tail * 0.45, xk, y - r * 0.3), fill=(232, 30, 52, a), width=max(2, int(r * 1.5)))
                    wd.ellipse((xk - r, y - r, xk + r, y + r), fill=(232, 30, 52, a))
                    wd.ellipse((xk - r * 0.55, y - r * 0.55, xk - r * 0.05, y - r * 0.05), fill=(255, 206, 213, int(a * 0.8)))
    img.alpha_composite(ov)


def scene_intro(img, t):
    d = ImageDraw.Draw(img)
    p = seg(t, 0.15, 1.25)
    e = ease_out(p)
    cx, cy = 960, 560
    r1 = 400 + 40 * math.sin(t * 1.6)
    d.ellipse((cx - r1, cy - r1, cx + r1, cy + r1), outline=(96, 10, 24, int(120 * e)), width=3)
    r2 = 290 + 24 * math.sin(t * 2.1)
    d.ellipse((cx - r2, cy - r2, cx + r2, cy + r2), outline=(190, 26, 46, int(170 * e)), width=3)
    sc = lerp(0.86, 1.0, ease_back(p))
    f = SBL(int(160 * sc))
    text_glow(img, (960, int(388 + (1 - e) * 44)), "BLOODREWIND", f, fill=WHITE, glow=(255, 30, 55), radius=34, alpha=e, anchor="ma")
    d = ImageDraw.Draw(img)
    a2 = seg(t, 0.9, 1.5)
    d.line((960 - 360 * ease_out(a2), 622, 960 + 360 * ease_out(a2), 622), fill=(200, 36, 56, int(200 * a2)), width=2)
    d.text((960, 654), "S E A R C H   A N Y T H I N G   Y O U   S A W   ·   W R I T T E N   I N   B L O O D", font=SB(24), fill=(240, 180, 190, int(235 * a2)), anchor="ma")
    a3 = seg(t, 1.5, 2.1)
    d.text((960, 724), "Windows OCR  ·  SQLite FTS5  ·  1.80 MB  ·  0 network  ·  " + VERSION, font=SR(24), fill=(176, 130, 140, int(225 * a3)), anchor="ma")
    draw_intro_bar(img, t)


# ================================================================================================
# overlays shared by the live demo
# ================================================================================================
def draw_caption(img, t, start, end, title, sub):
    if t < start - 0.01 or t > end + 0.01:
        return
    a = seg(t, start, start + 0.25) * (1 - seg(t, end - 0.22, end))
    if a <= 0.004:
        return
    ft = SB(40); fs = SR(22)
    w = max(ft.getlength(title), fs.getlength(sub)) + 34 + 44
    h = 126
    y = 902
    x = 96 - (1 - ease_out(seg(t, start, start + 0.35))) * 44
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    rr(d, (x, y, x + w, y + h), 24, fill=(11, 3, 7, int(241 * a)), outline=(132, 30, 44, int(210 * a)), width=2)
    d.rectangle((x, y + 22, x + 8, y + h - 22), fill=(255, 54, 74, int(255 * a)))
    d.text((x + 36, y + 16), title, font=ft, fill=(255, 238, 242, int(255 * a)))
    d.text((x + 36, y + 72), sub, font=fs, fill=(212, 172, 180, int(242 * a)))
    img.alpha_composite(ov)


def chip(d, x, y, text, a, active=False, w=None, h=46, fs=20, dot=None):
    if a <= 0.01:
        return 0
    f = SSB(fs)
    tw = f.getlength(text) + 26
    if w is None:
        w = int(tw + 42 + (16 if dot is not None else 0))
    fill = (118, 18, 36, int(238 * a)) if active else (26, 10, 15, int(214 * a))
    line = (255, 84, 100, int(235 * a)) if active else (92, 28, 42, int(215 * a))
    rr(d, (x, y, x + w, y + h), h // 2, fill=fill, outline=line, width=2)
    tx = x + 22
    if dot is not None:
        d.ellipse((tx, y + h // 2 - 6, tx + 12, y + h // 2 + 6), fill=dot + (int(255 * a),))
        tx += 22
    d.text((tx, y + (h - 28) // 2 - 1), text, font=f, fill=((255, 236, 240) if active else (216, 182, 190)) + (int(250 * a),))
    return w


def chip_width(text, dot=None, fs=20):
    return int(SSB(fs).getlength(text) + 26 + 42 + (16 if dot is not None else 0))


def overlay_chips(img, rt):
    """Status chips bottom-right (two slots: bottom y=984, above y=930)."""
    wins = []
    pulse = mix(RED, (255, 190, 196), 0.5 + 0.5 * math.sin(rt * 3.6))
    # bottom slot
    wins.append((984, 0.60, A_HOT - 0.10, "RECORDING  ·  every 4 s", False, pulse))
    wins.append((984, A_HOT + 0.05, A_SHOWN + 0.14, "CAPTURE PAUSED  ·  palette open", True, None))
    wins.append((984, A_SHOWN + 0.28, LIVE_LEN + 0.10, "4 MATCHES  ·  FTS5 RANKED", True, (255, 224, 228)))
    # slot above
    wins.append((930, 0.85, S2 - 0.15, "OFFLINE  ·  0 NETWORK", False, None))
    wins.append((930, S2 + 0.15, S3 - 0.15, "WINDOWS OCR  ·  on-device", False, None))
    wins.append((930, S3 + 0.15, S4 - 0.15, "SQLITE FTS5  ·  32 KB DB", False, None))
    wins.append((930, S4 + 0.15, A_HOT - 0.10, "0 AI MODEL  ·  0 CLOUD", False, None))
    wins.append((930, A_HOT + 0.05, LIVE_LEN + 0.10, "4 screens  ·  32 KB  ·  local only", False, None))
    ov = None
    for (y, a, b, text, active, dot) in wins:
        if rt < a - 0.01 or rt > b + 0.01:
            continue
        al = seg(rt, a, a + 0.25) * (1 - seg(rt, b - 0.22, b))
        if al <= 0.01:
            continue
        if ov is None:
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        w = chip_width(text, dot)
        x = W - 96 - w + (1 - ease_out(seg(rt, a, a + 0.35))) * 30
        chip(d, x, y, text, al, active=active, w=w, dot=dot)
    if ov is not None:
        img.alpha_composite(ov)


def build_captions():
    return [
        (0.30, 2.75, "You just use your PC.",
         "BloodRewind quietly remembers what was on screen — every 4 seconds."),
        (2.85, S2 - 0.22, "Every 4 seconds, it looks for change.",
         "New screens are saved · unchanged ones are skipped · nothing leaves the machine."),
        (S2 + 0.16, S2 + 2.72, "Not a video. Searchable text.",
         "Each screen becomes a JPEG thumbnail plus text read by Windows OCR."),
        (S2 + 2.82, S3 - 0.24, "No AI model. No NPU. No cloud.",
         "Just the OCR that already ships with Windows — offline and on-device."),
        (S3 + 0.15, S3 + 2.68, "Errors, invoices, chats, code.",
         "Everything that flashes past is already indexed — nothing to bookmark."),
        (S3 + 2.78, S4 - 0.20, "One SQLite file. 32 KB for four screens.",
         "Full-text search with FTS5 · thumbnails stored inline · 0 Electron, 0 JS."),
        (S4 + 0.15, S4 + 2.75, "Then you remember one word.",
         "The name on an invoice. An error code. A line from a chat."),
        (S4 + 2.85, A_HOT - 0.08, "Press Ctrl+Shift+Space.",
         "The palette opens over any app — and capture pauses while it is open."),
        (A_HOT + 0.02, A_TYPE0 + 0.24, "Every recent screen, one keystroke away.",
         "Thumbnails, app, time and OCR text — already loaded before you type."),
        (A_TYPE0 + 0.34, A_RESULT + 0.22, "Type any word you saw.",
         "blue velvet → four ranked matches from notes, invoice, terminal and chat."),
        (A_RESULT + 0.32, LIVE_LEN - 0.05, "The screen comes back.",
         "Enter opens the full screenshot · ↑↓ moves · Esc closes · 100% local."),
    ]


CAPTIONS = build_captions()


# ================================================================================================
# live scene
# ================================================================================================
def scene_live(t, live):
    rt = t - LIVE_START
    k = int(round((REC_T0 + rt) * FPS))
    src = live.frame(k)
    scene = src.convert("RGBA")
    overlay_chips(scene, rt)
    for (a, b, title, sub) in CAPTIONS:
        draw_caption(scene, rt, a, b, title, sub)
    # enter/exit fades
    fin = 1 - seg(rt, 0.0, 0.22)
    fout = seg(rt, LIVE_LEN - 0.22, LIVE_LEN)
    dark = max(fin, fout)
    if dark > 0.004:
        scene.alpha_composite(Image.new("RGBA", (W, H), (8, 2, 5, int(255 * dark))))
    return scene


# ================================================================================================
# stat cards (CARDS_START .. CARDS_END)
# ================================================================================================
def scene_cards(img, t):
    d = ImageDraw.Draw(img)
    lt = t - CARDS_START
    d.text((96, 128), "Small. Silent. Local.", font=SB(62), fill=(255, 234, 238, int(255 * seg(lt, 0.02, 0.32))))
    cards = [
        ("1.80 MB", "EXECUTABLE", "single native .exe"),
        ("0.35 ms", "FTS5 COUNT QUERY", "on a 20,000-frame index"),
        ("0", "NETWORK CALLS", "no sockets · local SQLite"),
        ("14 / 14", "TESTS GREEN", "model · store · bridge"),
    ]
    for i, (big, small, sub) in enumerate(cards):
        st = 0.26 + i * 0.28
        p = ease_back(seg(lt, st, st + 0.45))
        a = seg(lt, st, st + 0.25)
        if a <= 0:
            continue
        cw, ch = 405, 292
        x = 96 + i * 438
        y = 300 + (1 - p) * 66
        rr(d, (x, y, x + cw, y + ch), 24, fill=(28, 9, 15, int(240 * a)), outline=(150, 32, 48, int(220 * a)), width=2)
        d.rectangle((x + 36, y + 34, x + 84, y + 39), fill=(255, 64, 84, int(255 * a)))
        d.text((x + 36, y + 64), big, font=SBL(64), fill=(255, 240, 243, int(255 * a)))
        d.text((x + 36, y + 158), small, font=SB(20), fill=(255, 110, 126, int(255 * a)))
        d.text((x + 36, y + 206), sub, font=SR(21), fill=(204, 166, 174, int(238 * a)))
    a3 = seg(lt, 1.9, 2.3)
    d.text((96, 668), "Pure Blood 0.0.23  ·  Windows OCR  ·  SQLite FTS5  ·  0 Electron  ·  0 JS  ·  0 AI model  ·  MIT", font=SR(27), fill=(214, 176, 184, int(235 * a3)))
    a4 = seg(lt, 2.25, 2.65)
    d.text((96, 722), "Windows 10/11 x64  ·  unsigned preview  ·  source, build script and checksums on GitHub", font=SR(23), fill=(160, 120, 130, int(225 * a4)))


# ================================================================================================
# outro (CARDS_END .. DUR)
# ================================================================================================
def scene_close(img, t, url=REPO_URL):
    lt = t - CARDS_END
    d = ImageDraw.Draw(img)
    p = ease_out(seg(lt, 0.05, 0.70))
    if p <= 0.01:
        return
    cx, cy = 960, 320
    r_out = 186 + 14 * math.sin(t * 2.2)
    d.ellipse((cx - r_out, cy - r_out, cx + r_out, cy + r_out), fill=(22, 4, 8, int(245 * p)), outline=(190, 26, 46, int(220 * p)), width=4)
    d.ellipse((cx - 96, cy - 96, cx + 96, cy + 96), fill=(10, 2, 4, int(255 * p)))
    d.arc((cx - 96, cy - 96, cx + 96, cy + 96), 200, 340, fill=(255, 86, 102, int(255 * p)), width=9)
    drop_icon(d, cx, cy - 2, 52, ink=(255, 58, 76), gloss=(255, 214, 220))
    text_glow(img, (960, 532), "BLOODREWIND", SBL(124), fill=WHITE, glow=(255, 30, 55), radius=24, alpha=p, anchor="ma")
    d = ImageDraw.Draw(img)
    a2 = seg(lt, 0.55, 0.95)
    d.text((960, 706), "Search anything you saw on screen.", font=SB(35), fill=(255, 108, 124, int(255 * a2)), anchor="ma")
    a3 = seg(lt, 0.80, 1.20)
    rr(d, (566, 782, 1354, 866), 42, fill=(255, 54, 74, int(255 * a3)))
    d.text((960, 801), "Download for Windows  ·  " + VERSION, font=SB(30), fill=(20, 3, 6, int(255 * a3)), anchor="ma")
    d.text((960, 902), url, font=MONO(25), fill=(240, 200, 208, int(245 * a3)), anchor="ma")
    d.text((960, 954), "1.80 MB executable  ·  offline  ·  local-only  ·  0 network  ·  MIT", font=SR(22), fill=(178, 134, 144, int(232 * a3)), anchor="ma")


# ================================================================================================
# frame assembly
# ================================================================================================
FLASHES = [LIVE_START, CARDS_START, CARDS_END]


def render_frame(t, live, url=REPO_URL):
    if LIVE_START - 0.001 <= t < CARDS_START - 0.001:
        img = scene_live(t, live)
    else:
        img = BG_RGBA.copy()
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_embers(ov, t)
        img.alpha_composite(ov)
        if t < LIVE_START:
            scene_intro(img, t)
        elif t < CARDS_END:
            scene_cards(img, t)
        else:
            scene_close(img, t, url)
            fo = seg(t, DUR - 0.65, DUR)
            if fo > 0:
                img.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * fo))))
    # transition flashes
    for bt in FLASHES:
        dt = abs(t - bt)
        if dt < 0.12:
            fa = int(110 * (1 - dt / 0.12))
            img.alpha_composite(Image.new("RGBA", (W, H), (255, 70, 90, fa)))
    img.alpha_composite(VIGNETTE)
    return img.convert("RGB")


# ================================================================================================
# audio
# ================================================================================================
def make_audio(path):
    sr = 44100
    n = int(DUR * sr)
    t = np.arange(n, dtype=np.float64) / sr
    L = np.zeros(n, np.float64)
    R = np.zeros(n, np.float64)
    # dark drone pad
    for f, amp, det in [(55.0, 0.15, 0.998), (82.5, 0.095, 1.003), (110.0, 0.055, 0.997)]:
        env = np.clip(t / 1.5, 0, 1) * np.clip((DUR - 0.5 - t) / 2.6, 0, 1)
        mod = 0.72 + 0.28 * np.sin(2 * np.pi * 0.11 * t + f)
        L += amp * env * mod * np.sin(2 * np.pi * f * t)
        R += amp * env * mod * np.sin(2 * np.pi * f * det * t + 0.4)
    # heartbeat kick, 100 BPM double thump
    beat = 0.6
    k = 0.0
    while k < DUR:
        for off, amp in [(0.0, 0.5), (0.17, 0.29)]:
            st = k + off
            if st >= DUR:
                break
            i0 = int(st * sr)
            ln = int(0.28 * sr)
            tt = np.arange(min(ln, n - i0)) / sr
            f = 82 * np.exp(-tt * 16) + 42
            ph = 2 * np.pi * np.cumsum(f) / sr
            env = np.exp(-tt * 11) * np.clip(tt * 90, 0, 1)
            sig = amp * env * np.sin(ph)
            L[i0:i0 + len(tt)] += sig
            R[i0:i0 + len(tt)] += sig * 0.96
        k += beat
    # high pulse ticks on 8ths
    k = 0.0
    while k < DUR:
        i0 = int(k * sr)
        ln = int(0.05 * sr)
        if i0 + ln < n:
            tt = np.arange(ln) / sr
            env = np.exp(-tt * 55)
            sig = 0.045 * env * np.sin(2 * np.pi * 1760 * tt)
            L[i0:i0 + ln] += sig
            R[i0:i0 + ln] += sig * 0.6
        k += 0.3
    # risers before scene cuts / transitions
    rng = np.random.default_rng(3)
    risers = [0.3, LIVE_START - 0.05, T(S2), T(S3), T(S4), T(A_HOT), T(A_SHOWN), CARDS_START - 0.05, CARDS_END - 0.05]
    for bt in risers:
        i0 = int((bt - 0.28) * sr)
        ln = int(0.36 * sr)
        if i0 < 0 or i0 + ln >= n:
            continue
        tt = np.arange(ln) / sr
        noise = rng.normal(0, 1, ln)
        noise = np.concatenate([[0], np.diff(noise)])
        env = (tt / 0.28) ** 2.2 * np.where(tt < 0.28, 1.0, np.exp(-(tt - 0.28) * 26))
        env = np.clip(env, 0, 1)
        sig = 0.2 * env * noise
        L[i0:i0 + ln] += sig
        R[i0:i0 + ln] += np.roll(sig, 40) * 0.9
    # chord hits: intro, palette opens, matches found, outro
    chords = [
        (0.2, [146.83, 220.0, 293.66], 0.14),
        (T(A_PAL), [164.81, 246.94, 329.63], 0.11),
        (T(A_SHOWN + 0.08), [220.0, 277.18, 329.63, 440.0], 0.10),
        (CARDS_END + 0.05, [110.0, 164.81, 220.0], 0.14),
    ]
    for st, freqs, amp in chords:
        i0 = int(st * sr)
        ln = int(2.2 * sr)
        if i0 < 0 or i0 >= n:
            continue
        tt = np.arange(min(ln, n - i0)) / sr
        env = np.exp(-tt * 2.0) * np.clip(tt * 30, 0, 1)
        sig = np.zeros(len(tt))
        for f in freqs:
            sig += np.sin(2 * np.pi * f * tt) * 0.5
        L[i0:i0 + len(tt)] += amp * env * sig
        R[i0:i0 + len(tt)] += amp * env * np.roll(sig, 60)
    # soft key blips for the ten characters of the query (typed between query:start and query:end)
    qlen = len(QUERY)
    for k, ch in enumerate(QUERY):
        st = T(A_TYPE0 + (A_TYPE1 - A_TYPE0) * (k + 0.35) / qlen)
        i0 = int(st * sr)
        ln = int(0.045 * sr)
        if i0 < 0 or i0 + ln >= n:
            continue
        tt = np.arange(ln) / sr
        base = 760.0 if ch == " " else 1150.0
        f = base * np.exp(-tt * 30) + 520.0
        ph = 2 * np.pi * np.cumsum(f) / sr
        env = np.exp(-tt * 95) * np.clip(tt * 1200, 0, 1)
        sig = (0.032 if ch == " " else 0.055) * env * np.sin(ph)
        L[i0:i0 + ln] += sig
        R[i0:i0 + ln] += sig * 0.9
    # edges + limiter
    fade = np.clip(t / 0.25, 0, 1) * np.clip((DUR - t) / 0.8, 0, 1)
    L *= fade; R *= fade
    peak = max(np.max(np.abs(L)), np.max(np.abs(R)), 1e-6)
    if peak > 0.92:
        L *= 0.92 / peak; R *= 0.92 / peak
    data = np.stack([L, R], axis=1)
    pcm = np.clip(data * 32767, -32767, 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# ================================================================================================
# main
# ================================================================================================
DEFAULT_PREVIEW = [1.2, 2.8, 3.9, 6.0, 8.8, 12.5, 15.0, 18.5, 21.5, 24.6, 26.2, 27.9, 29.6, 31.5, 33.9, 36.4, 38.9, 41.5]


def arg_value(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return default


def write_align():
    out = dict(AL)
    out.update({"live_start": LIVE_START, "live_len": LIVE_LEN, "cards_start": CARDS_START, "cards_end": CARDS_END, "dur": DUR})
    with open(os.path.join(WORK, "align.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)


def main():
    url = arg_value("--url", REPO_URL)
    if "--preview" in sys.argv:
        i = sys.argv.index("--preview")
        times = []
        for x in sys.argv[i + 1:]:
            try:
                times.append(float(x))
            except ValueError:
                break
        if not times:
            times = DEFAULT_PREVIEW
        live = Live(os.path.join(WORK, "rec.mp4"))
        for tt in times:
            im = render_frame(tt, live, url)
            out = os.path.join(WORK, f"preview_{tt:.2f}.png")
            im.save(out)
            im.resize((1280, 720), Image.LANCZOS).save(os.path.join(WORK, f"preview_{tt:.2f}_s.png"))
            print("preview", tt, flush=True)
        live.close()
        return
    write_align()
    print("alignment:", {k: round(v, 3) for k, v in AL.items()}, flush=True)
    wav = os.path.join(WORK, "audio.wav")
    make_audio(wav)
    out_name = arg_value("--out", "bloodrewind-demo.mp4")
    out = out_name if os.path.isabs(out_name) else os.path.join(ROOT, out_name)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
           "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
           "-profile:v", "high", "-level", "4.1", "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
           "-shortest", "-movflags", "+faststart", out]
    live = Live(os.path.join(WORK, "rec.mp4"))
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = int(round(DUR * FPS))
    for i in range(total):
        t = i / FPS
        fr = render_frame(t, live)
        proc.stdin.write(fr.tobytes())
        if i % 150 == 0:
            print(f"frame {i}/{total}  t={t:.2f}s", flush=True)
    proc.stdin.close()
    proc.wait()
    live.close()
    print("wrote", out, "rc", proc.returncode, flush=True)


if __name__ == "__main__":
    main()
