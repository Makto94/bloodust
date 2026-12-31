"""The video for v0.2.2. video.py OUT.mp4 [FRAME.png N]   Bars grow in proportion to the measured values of docs/numbers.md, one scale per scene."""
import math, random, subprocess, sys
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
W, H, FPS = 1920, 1080, 30
F = "/usr/share/fonts/open-sans/OpenSans-%s.ttf"
fonts = {}
def font(size, w="Bold"): return fonts.setdefault((size, w), ImageFont.truetype(F % w, size))
RED, BLUE, GREY, INK, SOFT = (226, 48, 62), (62, 126, 226), (120, 132, 152), (238, 241, 247), (150, 159, 177)
SCENES = [
    ("One row by key", "requests per second, over TCP, PostgreSQL 18, two server cores", [("BlooDust", 45629, RED), ("axum (Rust)", 40599, BLUE), ("Blood pkg/http + pkg/pg", 13306, GREY)], "3.3x Blood's own server. Level with axum."),
    ("Fortunes: read, sort, HTML", "requests per second, over TCP, a page made on the server", [("BlooDust", 28281, RED), ("axum (Rust)", 21018, BLUE), ("Blood pkg/http + pkg/pg", 9897, GREY)], "2.8x Blood's own server. Axum: too noisy to call."),
    ("JSON, no database", "requests per second, over a Unix socket", [("BlooDust", 73330, RED), ("vortex (Rust)", 92979, BLUE)], "Here vortex wins. BlooDust is made for PostgreSQL."),
]
INTRO, LEN, SITE = 84, 135, 180
END = INTRO + LEN * len(SCENES) + SITE
def ease(x): x = max(0., min(1., x)); return 1 - (1 - x) ** 3
def smooth(x): x = max(0., min(1., x)); return x * x * (3 - 2 * x)
def blend(c, a, base=(9, 11, 17)): return tuple(round(b + (x - b) * a) for x, b in zip(c, base))
base = Image.new("RGB", (W, H), (9, 11, 17)); g = ImageDraw.Draw(base)
glow = Image.new("RGB", (W, H)); q = ImageDraw.Draw(glow); q.ellipse((-500, 500, 900, 1500), fill=(58, 9, 16)); q.ellipse((1200, -600, 2500, 400), fill=(9, 22, 58))
base = ImageChops.add(base, glow.filter(ImageFilter.GaussianBlur(220))); g = ImageDraw.Draw(base)
for x in range(0, W, 80): g.line((x, 0, x, H), fill=(19, 23, 33))
for y in range(20, H, 80): g.line((0, y, W, y), fill=(19, 23, 33))
def frame(f):
    im = base.copy(); d = ImageDraw.Draw(im)
    def text(x, y, s, size, c=INK, a=1., w="Bold", anchor="ls"):
        if a > .01: d.text((x, y), s, font=font(size, w), fill=blend(c, a), anchor=anchor)
    if f < INTRO:
        a = ease((f - 4) / 18); out = 1 - smooth((f - INTRO + 9) / 9); half = d.textlength("BlooDust", font=font(210)) / 2
        x = W / 2 - half; text(x, 560 + 50 * (1 - a), "Bloo", 210, INK, a * out); text(x + d.textlength("Bloo", font=font(210)), 560 + 50 * (1 - a), "Dust", 210, RED, a * out)
        text(W / 2, 660, "A web server engine and framework for Blood, built around PostgreSQL", 44, SOFT, ease((f - 20) / 16) * out, "Semibold", "ms")
        text(W / 2, 740, "v0.2.2", 44, INK, ease((f - 30) / 16) * out, "Bold", "ms"); return im
    k = (f - INTRO) // LEN
    if k < len(SCENES):
        u = f - INTRO - k * LEN; title, unit, rows, verdict = SCENES[k]; out = 1 - smooth((u - LEN + 9) / 9); a = ease(u / 14) * out
        text(120 - 60 * (1 - a), 190, title, 82, INK, a); text(122, 250, unit, 34, SOFT, a, "Semibold")
        grow = smooth((u - 10) / 55); top = max(v for _, v, _ in rows)
        for i, (name, v, c) in enumerate(rows):
            y = 340 + i * 175; w = 1440 * v / top * grow; text(122, y + 30, name, 38, INK, a, "Semibold")
            if w > 8:
                d.rounded_rectangle((120, y + 48, 120 + w, y + 122), 10, fill=blend(c, .92 * a)); d.rounded_rectangle((120 + max(0, w - 14), y + 48, 120 + w, y + 122), 7, fill=blend(tuple(min(255, x + 70) for x in c), a))
                r = random.Random(i * 99 + f)
                if 0.02 < grow < .985:
                    for _ in range(round(26 * v / top)):
                        x = 120 + w - r.random() ** 2 * 150; z = y + 85 + (r.random() - .5) * 130; s = 2 + 4 * r.random(); d.ellipse((x, z, x + s, z + s), fill=blend(tuple(min(255, n + 90) for n in c), .8 * a))
                text(120 + w + 22, y + 101, f"{round(v * grow):,}", 50, INK, a)
        text(120, 945, verdict, 58, INK, ease((u - 66) / 12) * out)
        text(120, 1015, "Medians on a noisy shared server, measured on v0.2.0. Ratios are taken round by round. Not official TechEmpower results.", 27, SOFT, a, "Semibold"); return im
    u = f - INTRO - LEN * len(SCENES)
    def line(at, y, s, size, c=INK, w="Bold"): a = ease((u - at) / 16); text(120 + 70 * (1 - a), y, s, size, c, a, w)
    line(4, 210, "Then next to a real site's engine", 48, SOFT, "Semibold")
    n = ease((u - 14) / 40); line(12, 350, f"{round(20631 * n):,} reads of clubs people really visit", 78)
    line(32, 470, "0 different answers", 78, RED); line(48, 590, "26% less CPU than the engine it runs today", 78)
    line(66, 665, "Live database, read only, same requests to both. It has not served visitors yet.", 34, SOFT, "Semibold")
    line(66, 712, "The two were built with different Blood compilers; the CPU figure is from the longer run, 18,346 reads.", 34, SOFT, "Semibold")
    line(84, 890, "github.com/Makto94/bloodust", 60); line(92, 950, "Pre-alpha, like Blood itself. Every number and its limits are in docs/numbers.md", 34, SOFT, "Semibold"); return im
if len(sys.argv) > 3: frame(int(sys.argv[3])).save(sys.argv[2]); sys.exit()
p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", sys.argv[1]], stdin=subprocess.PIPE)
for f in range(END): p.stdin.write(frame(f).tobytes())
p.stdin.close(); sys.exit(p.wait())
