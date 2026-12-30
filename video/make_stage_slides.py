"""Generates the four 1920x1080 blood-themed 'work screen' slides shown on the stage while the
real BloodRewind app records, OCRs and searches them. Synthetic content only.

Run: python make_stage_slides.py  ->  work/slide1.png .. slide4.png
"""
import math, os
from datetime import datetime, timedelta
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")
os.makedirs(WORK, exist_ok=True)

# Slide clocks use the real current time so the fake taskbars match the recording timestamps.
NOW = datetime.now()
def hhmm(dt):
    return dt.strftime("%H:%M")
CLOCK = NOW.strftime("%H:%M  ·  %a %d %b")

W, H, S = 1920, 1080, 2
FONTS = r"C:\Windows\Fonts"
RED = (255, 64, 84)
RED2 = (255, 118, 132)
CRIMSON = (200, 28, 50)
DEEP = (86, 8, 20)
WHITE = (250, 240, 242)
MUTED = (190, 150, 160)
DIM = (140, 104, 114)


def F(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), int(round(size * S)))


SB = lambda s: F("segoeuib.ttf", s)
SBL = lambda s: F("seguibl.ttf", s)
SSB = lambda s: F("seguisb.ttf", s)
SR = lambda s: F("segoeui.ttf", s)
MONO = lambda s: F("consola.ttf", s)
MONOB = lambda s: F("consolab.ttf", s)


def wallpaper():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx, ny = xx / W, yy / H
    base = np.zeros((H, W, 3), np.float32)
    base[..., 0] = 9; base[..., 1] = 3; base[..., 2] = 5
    for (cx, cy, rad, col, strength) in [
        (0.82, 0.18, 0.62, (160, 12, 30), 0.95),
        (0.10, 0.92, 0.58, (82, 6, 18), 0.85),
        (0.48, 0.48, 0.9, (30, 2, 6), 0.65),
    ]:
        d = np.sqrt((nx - cx) ** 2 + ((ny - cy) * 0.85) ** 2) / rad
        g = np.clip(1 - d, 0, 1) ** 2.3
        for k in range(3):
            base[..., k] += col[k] * g * strength
    # faint diagonal veins / grid
    gx = (np.abs(((xx % 120) - 60)) < 1.0).astype(np.float32)
    gy = (np.abs(((yy % 120) - 60)) < 1.0).astype(np.float32)
    grid = np.clip(gx + gy, 0, 1) * 0.035
    base[..., 0] += 90 * grid; base[..., 1] += 10 * grid; base[..., 2] += 18 * grid
    vig = 1.0 - 0.55 * ((((nx - 0.5) * 2) ** 2 + ((ny - 0.5) * 2) ** 2) ** 1.2) * 0.5
    base *= vig[..., None]
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").resize((W * S, H * S), Image.BICUBIC)


class Canvas:
    def __init__(self, light=False):
        self.img = wallpaper().convert("RGBA")
        self.d = ImageDraw.Draw(self.img)
        self.light = light

    def rr(self, x0, y0, x1, y1, r, fill=None, outline=None, width=1):
        self.d.rounded_rectangle((x0 * S, y0 * S, x1 * S, y1 * S), radius=r * S, fill=fill, outline=outline, width=max(1, int(round(width * S))))

    def rect(self, x0, y0, x1, y1, fill):
        self.d.rectangle((x0 * S, y0 * S, x1 * S, y1 * S), fill=fill)

    def line(self, x0, y0, x1, y1, fill, width=1):
        self.d.line((x0 * S, y0 * S, x1 * S, y1 * S), fill=fill, width=max(1, int(round(width * S))))

    def circle(self, cx, cy, r, fill=None, outline=None, width=1):
        self.d.ellipse(((cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S), fill=fill, outline=outline, width=max(1, int(round(width * S))))

    def text(self, x, y, s, font, fill, anchor="la"):
        self.d.text((x * S, y * S), s, font=font, fill=fill, anchor=anchor)

    def width(self, s, font):
        return self.d.textlength(s, font=font) / S

    def save(self, name):
        out = self.img.convert("RGB").resize((W, H), Image.LANCZOS)
        path = os.path.join(WORK, name)
        out.save(path)
        print("wrote", path)


def chrome(c, x0, y0, x1, y1, title, dark=True, bar=None, accent=RED):
    c.rr(x0 + 6, y0 + 12, x1 + 6, y1 + 12, 26, fill=(0, 0, 0, 120))
    c.rr(x0, y0, x1, y1, 26, fill=(18, 8, 12, 255) if dark else (246, 242, 236, 255), outline=(96, 30, 44, 255) if dark else (200, 180, 170, 255), width=1.4)
    bar_fill = bar if bar else ((26, 12, 17, 255) if dark else (238, 232, 224, 255))
    c.rr(x0, y0, x1, y0 + 58, 26, fill=bar_fill, outline=None)
    c.rect(x0 + 1, y0 + 40, x1 - 1, y0 + 58, bar_fill)
    c.line(x0, y0 + 58, x1, y0 + 58, (66, 22, 32, 255) if dark else (206, 190, 180, 255), 1.2)
    for i, col in enumerate([(255, 86, 102), (255, 180, 96), (96, 200, 150)]):
        c.circle(x0 + 28 + i * 22, y0 + 29, 6.5, fill=col)
    tcol = (222, 190, 198, 255) if dark else (90, 70, 72, 255)
    c.text((x0 + x1) / 2, y0 + 15, title, SSB(19), tcol, anchor="ma")


def taskbar(c, clock=None):
    if clock is None:
        clock = CLOCK
    y0 = 1006
    c.rect(0, y0, W, H, (10, 4, 7, 255))
    c.line(0, y0, W, y0, (74, 24, 36, 255), 1.2)
    # left: start mark + generic app pills
    c.rr(28, y0 + 20, 64, y0 + 56, 10, fill=(230, 30, 56, 255))
    c.text(74, y0 + 22, "Activity", SSB(17), (222, 190, 198, 255))
    for i, lab in enumerate(["Notes", "Mail", "Terminal", "Chat"]):
        c.text(178 + i * 92, y0 + 22, lab, SR(17), (150, 112, 122, 255))
    c.text(W - 30, y0 + 22, clock, SSB(17), (222, 190, 198, 255), anchor="ra")
    # generic status glyphs (wifi / volume / battery)
    bx = W - 300
    c.circle(bx, y0 + 38, 5, fill=(120, 210, 150, 255))
    c.rr(bx + 20, y0 + 31, bx + 52, y0 + 45, 4, outline=(190, 190, 190, 255), width=1.5)
    c.rect(bx + 23, y0 + 34, bx + 42, y0 + 42, (120, 210, 150, 255))


def slide1_notes():
    c = Canvas()
    taskbar(c)
    x0, y0, x1, y1 = 150, 86, 1770, 968
    chrome(c, x0, y0, x1, y1, "Notes  —  Q4 Launch Notes")
    # sidebar
    c.rr(x0 + 1, y0 + 59, x0 + 340, y1 - 1, 24, fill=(25, 11, 16, 255))
    c.rect(x0 + 300, y0 + 59, x0 + 340, y1 - 1, (25, 11, 16, 255))
    c.line(x0 + 340, y0 + 59, x0 + 340, y1 - 1, (58, 22, 30, 255), 1.2)
    c.circle(x0 + 48, y0 + 112, 11, fill=(232, 34, 58, 255))
    c.text(x0 + 70, y0 + 94, "Notes", SB(26), (255, 235, 239, 255))
    items = [("All notes", False), ("Launch plan", True), ("Design review", False), ("Invoices", False), ("Inbox", False)]
    for i, (lab, sel) in enumerate(items):
        yy = y0 + 164 + i * 58
        if sel:
            c.rr(x0 + 20, yy - 8, x0 + 320, yy + 40, 12, fill=(118, 18, 36, 255), outline=(255, 80, 98, 255), width=1.2)
        c.text(x0 + 44, yy, lab, SSB(22), (255, 236, 240, 255) if sel else (186, 146, 156, 255))
    # main text
    tx = x0 + 400
    c.text(tx, y0 + 100, "PROJECT NOTES   ·   TODAY " + hhmm(NOW), SSB(21), (255, 104, 120, 255))
    c.text(tx, y0 + 138, "Q4 Launch Notes", SBL(68), (255, 242, 244, 255))
    c.line(tx, y0 + 240, x1 - 70, y0 + 240, (66, 24, 34, 255), 1.2)
    lines = [
        "Ship BloodRewind v0.1.0 on Tuesday.",
        "Fix: error 0x8007 in kernelbase.dll",
        "Owner: Ahmed  ·  review at 16:30",
    ]
    yy = y0 + 276
    for ln in lines:
        c.circle(tx + 10, yy + 22, 6, fill=(255, 74, 92, 255))
        c.text(tx + 34, yy, ln, SR(33), (240, 222, 226, 255))
        yy += 72
    # callout with the demo phrase
    c.rr(tx, yy + 16, x1 - 70, yy + 136, 18, fill=(86, 12, 26, 255), outline=(255, 78, 96, 255), width=1.8)
    c.rect(tx + 18, yy + 34, tx + 26, yy + 118, (255, 70, 90, 255))
    c.text(tx + 48, yy + 34, "DEMO PHRASE", SSB(18), (255, 130, 144, 255))
    c.text(tx + 48, yy + 62, "blue velvet 4821", SB(44), (255, 244, 246, 255))
    # subtle footer hint
    c.text(tx, y1 - 70, "autosaved  ·  local notes", SR(19), (132, 98, 108, 255))
    c.save("slide1.png")


def slide2_invoice():
    c = Canvas()
    taskbar(c)
    x0, y0, x1, y1 = 190, 78, 1730, 976
    chrome(c, x0, y0, x1, y1, "", dark=True)
    # browser url pill area
    c.rr(x0 + 140, y0 + 13, x0 + 780, y0 + 45, 16, fill=(14, 6, 9, 255), outline=(74, 26, 38, 255), width=1)
    c.text(x0 + 164, y0 + 18, "billing.velvet.studio/invoice/A-10428", SR(17), (190, 160, 168, 255))
    # light invoice paper
    c.rr(x0 + 26, y0 + 82, x1 - 26, y1 - 24, 18, fill=(247, 243, 236, 255))
    px0, py0, px1 = x0 + 86, y0 + 126, x1 - 86
    ink = (34, 24, 26, 255); subm = (108, 92, 94, 255); line = (214, 202, 194, 255)
    c.text(px0, py0, "Blue Velvet Studio", SBL(40), ink)
    c.text(px0, py0 + 56, "18 Marlow Lane  ·  Design & motion", SR(22), subm)
    c.text(px1, py0 - 4, "INVOICE", SBL(44), RED, anchor="ra")
    c.text(px1, py0 + 58, "#A-10428", SB(30), ink, anchor="ra")
    c.line(px0, py0 + 118, px1, py0 + 118, line, 1.6)
    c.text(px0, py0 + 148, "BILLED TO", SSB(19), subm)
    c.text(px0, py0 + 178, "Northstar Labs  ·  accounts@northstar.example", SR(27), ink)
    c.text(px1, py0 + 148, "DUE DATE", SSB(19), subm, anchor="ra")
    c.text(px1, py0 + 178, "2027-01-15", SB(29), ink, anchor="ra")
    rows = [("Brand identity sprint", "3200.00"), ("Motion launch package", "1621.00")]
    yy = py0 + 286
    c.line(px0, yy - 12, px1, yy - 12, line, 1.4)
    for name, amt in rows:
        c.text(px0, yy + 6, name, SR(30), ink)
        c.text(px1, yy + 6, amt + " USD", SB(30), ink, anchor="ra")
        yy += 64
    c.line(px0, yy + 8, px1, yy + 8, line, 1.4)
    c.text(px0, yy + 36, "TOTAL AMOUNT DUE", SSB(24), subm)
    c.text(px0, yy + 74, "4821.00 USD", SBL(64), RED)
    c.rr(px1 - 380, yy + 36, px1, yy + 132, 16, fill=(252, 232, 235, 255), outline=(230, 120, 134, 255), width=1.4)
    c.text(px1 - 190, yy + 56, "Invoice  #A-10428", SB(28), (120, 20, 36, 255), anchor="ma")
    c.text(px1 - 190, yy + 94, "due 2027-01-15", SR(24), (150, 70, 82, 255), anchor="ma")
    c.text(px0, y1 - 76, "Thank you for your business.", SR(22), subm)
    c.save("slide2.png")


def slide3_terminal():
    c = Canvas()
    taskbar(c)
    x0, y0, x1, y1 = 150, 100, 1770, 958
    chrome(c, x0, y0, x1, y1, "Terminal  —  build log", dark=True)
    c.rr(x0 + 26, y0 + 82, x1 - 26, y1 - 26, 14, fill=(8, 5, 7, 255), outline=(56, 22, 30, 255), width=1)
    tx = x0 + 62
    yy = y0 + 112
    def line(parts, size=28):
        nonlocal yy
        x = tx
        for txt, fnt, col in parts:
            c.text(x, yy, txt, fnt, col)
            x += c.width(txt, fnt)
        yy += 52
    line([("PS C:\\dev\\bloodrewind> ", MONOB(28), (255, 110, 126)), ("npm run build --filter=bloodrewind", MONO(28), (244, 230, 234))])
    line([("> bloodrewind@0.1.0 build", MONO(28), (150, 122, 132))])
    line([("ok   ", MONOB(28), (110, 214, 154)), ("1.80 MB executable  ·  release", MONO(28), (240, 230, 232))])
    line([("warn ", MONOB(28), (255, 186, 96)), ("error 0x8007 in kernelbase.dll — retried, passed", MONO(28), (244, 224, 196))])
    line([("test ", MONOB(28), (110, 214, 154)), ("blue velvet test passed", MONO(28), (240, 230, 232))])
    line([("done ", MONOB(28), (110, 214, 154)), ("in 4.2s", MONO(28), (200, 170, 178))])
    yy += 12
    line([("PS C:\\dev\\bloodrewind> ", MONOB(28), (255, 110, 126))])
    c.rect(tx, yy - 3, tx + 15, yy + 34, (255, 88, 104, 255))
    c.save("slide3.png")


def avatar(c, cx, cy, ch, col):
    c.circle(cx, cy, 26, fill=col)
    c.text(cx, cy - 20, ch, SB(25), (255, 246, 248, 255), anchor="ma")


def slide4_chat():
    c = Canvas()
    taskbar(c)
    x0, y0, x1, y1 = 130, 78, 1790, 972
    chrome(c, x0, y0, x1, y1, "Pulse  —  #design", dark=True)
    # left rail
    c.rr(x0 + 1, y0 + 59, x0 + 92, y1 - 1, 24, fill=(22, 9, 14, 255))
    c.rect(x0 + 60, y0 + 59, x0 + 92, y1 - 1, (22, 9, 14, 255))
    c.rr(x0 + 30, y0 + 92, x0 + 64, y0 + 126, 10, fill=(230, 34, 58, 255))
    for i, col in enumerate([(70, 36, 44), (52, 30, 38), (44, 24, 32)]):
        c.rr(x0 + 30, y0 + 164 + i * 54, x0 + 64, y0 + 186 + i * 54, 7, fill=col)
    # channel header
    c.text(x0 + 132, y0 + 86, "# design", SB(32), (255, 240, 243, 255))
    c.text(x0 + 132, y0 + 130, "Blue Velvet launch  ·  4 members", SR(20), (166, 130, 140, 255))
    c.line(x0 + 100, y0 + 168, x1 - 1, y0 + 168, (54, 22, 30, 255), 1.2)
    msgs = [
        ("S", (214, 42, 62), "Sarah", hhmm(NOW - timedelta(minutes=4)), "the blue velvet draft is ready for review — conference room B"),
        ("A", (58, 128, 196), "Ahmed", hhmm(NOW - timedelta(minutes=3)), "great. shipping the launch video tomorrow"),
        ("P", (212, 146, 52), "Priya", hhmm(NOW - timedelta(minutes=2)), "0x8007 crash is fixed — build 4821 is green"),
    ]
    yy = y0 + 200
    for (ini, col, name, tm, text) in msgs:
        avatar(c, x0 + 152, yy + 28, ini, col)
        c.text(x0 + 200, yy + 2, name, SB(25), (255, 236, 240, 255))
        c.text(x0 + 200 + c.width(name, SB(25)) + 14, yy + 6, tm, SR(18), (150, 114, 124, 255))
        # wrap long text if needed
        maxw = x1 - 70 - (x0 + 200)
        words = text.split(" ")
        lines = []; cur = ""
        f = SR(30)
        for w in words:
            test = (cur + " " + w).strip()
            if c.width(test, f) > maxw and cur:
                lines.append(cur); cur = w
            else:
                cur = test
        if cur: lines.append(cur)
        ly = yy + 38
        for ln in lines:
            c.text(x0 + 200, ly, ln, f, (236, 222, 226, 255))
            ly += 42
        yy = ly + 28
    c.line(x0 + 100, y1 - 80, x1 - 40, y1 - 80, (54, 22, 30, 255), 1.2)
    c.text(x0 + 132, y1 - 62, "Message #design", SR(22), (130, 98, 108, 255))
    c.save("slide4.png")


if __name__ == "__main__":
    Image.new("RGB", (W, H), (4, 1, 3)).save(os.path.join(WORK, "slide0.png"))
    slide1_notes()
    slide2_invoice()
    slide3_terminal()
    slide4_chat()
