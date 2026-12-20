#!/usr/bin/env python3
"""Wordless picture: Santa's reindeer napping on the job, harness half on,
sleigh waiting, Santa tapping his boot with a pocket watch.

Pure Python stdlib. Draws at 2x (2048x2048), box-downscales to 1024x1024,
writes a PNG to /output/entry.png.
"""
import math
import os
import random
import struct
import zlib

S = 2            # supersample factor
W = 1024 * S
H = 1024 * S
buf = bytearray(W * H * 3)

# palette (flat picture-book colours)
INK = (43, 32, 54)
SKY_TOP = (18, 24, 68)
SKY_MID = (38, 48, 110)
SKY_LOW = (86, 84, 150)
MOON = (250, 240, 200)
SNOW = (240, 246, 255)
SNOW_SH = (196, 214, 242)
ROOF = (52, 48, 92)
HOUSE = (70, 60, 110)
WINDOW = (255, 196, 84)
PINE = (24, 84, 66)
PINE_D = (16, 60, 50)
BROWN = (166, 104, 62)
BROWN_D = (128, 76, 44)
BROWN_L = (196, 138, 90)
CREAM = (248, 226, 188)
MUZZLE = (232, 190, 150)
ANTLER = (110, 72, 44)
RED = (205, 38, 44)
RED_D = (158, 26, 36)
GOLD = (246, 190, 64)
GREEN = (38, 140, 84)
TEAL = (36, 140, 150)
PINK = (244, 150, 160)
WHITE = (255, 252, 246)
SKIN = (250, 204, 168)
BLACK = (34, 28, 40)


def _span(x0, x1, y, col):
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    buf[i:i + n * 3] = bytes(col) * n


def rect(x, y, w, h, col):
    x0, y0 = int(x * S), int(y * S)
    x1, y1 = int((x + w) * S) - 1, int((y + h) * S) - 1
    for yy in range(y0, y1 + 1):
        _span(x0, x1, yy, col)


def ellipse(cx, cy, rx, ry, col, rot=0.0):
    if rot == 0.0:
        y0, y1 = int((cy - ry) * S), int((cy + ry) * S)
        for yy in range(y0, y1 + 1):
            dy = (yy / S - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            _span(int((cx - dx) * S), int((cx + dx) * S), yy, col)
        return
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    ext = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2)
    exty = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2)
    x0, x1 = int((cx - ext) * S), int((cx + ext) * S)
    y0, y1 = int((cy - exty) * S), int((cy + exty) * S)
    for yy in range(y0, y1 + 1):
        py = yy / S - cy
        lo = None
        for xx in range(max(0, x0), min(W - 1, x1) + 1):
            px = xx / S - cx
            u = (px * ca + py * sa) / rx
            v = (-px * sa + py * ca) / ry
            if u * u + v * v <= 1.0:
                if lo is None:
                    lo = xx
                hi = xx
            elif lo is not None:
                break
        if lo is not None:
            _span(lo, hi, yy, col)


def disc(cx, cy, r, col):
    ellipse(cx, cy, r, r, col)


def glow(cx, cy, r, col, alpha):
    y0, y1 = int((cy - r) * S), int((cy + r) * S)
    x0, x1 = int((cx - r) * S), int((cx + r) * S)
    for yy in range(max(0, y0), min(H - 1, y1) + 1):
        for xx in range(max(0, x0), min(W - 1, x1) + 1):
            dx, dy = xx / S - cx, yy / S - cy
            d = math.sqrt(dx * dx + dy * dy) / r
            if d >= 1:
                continue
            a = alpha * (1 - d) ** 2
            i = (yy * W + xx) * 3
            buf[i] = int(buf[i] * (1 - a) + col[0] * a)
            buf[i + 1] = int(buf[i + 1] * (1 - a) + col[1] * a)
            buf[i + 2] = int(buf[i + 2] * (1 - a) + col[2] * a)


def polygon(pts, col):
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys) * S), int(max(ys) * S)
    n = len(pts)
    for yy in range(y0, y1 + 1):
        y = yy / S
        xs = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                xs.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(int(xs[i] * S), int(xs[i + 1] * S), yy, col)


def line(x1, y1, x2, y2, w, col):
    """Thick round-capped segment."""
    r = w / 2
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist / max(1.0, r * 0.7)))
    for i in range(steps + 1):
        t = i / steps
        disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, col)


def polyline(pts, w, col):
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, col)


def curve(p0, p1, p2, w, col, steps=40):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    polyline(pts, w, col)
    return pts


def arc(cx, cy, rx, ry, a0, a1, w, col, steps=36):
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    polyline(pts, w, col)


def outlined_ellipse(cx, cy, rx, ry, col, rot=0.0, ow=5):
    ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
    ellipse(cx, cy, rx, ry, col, rot)


def outlined_polygon(pts, col, ow=5):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    big = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1
        big.append((x + dx / d * ow, y + dy / d * ow))
    polygon(big, INK)
    polygon(pts, col)


def star(cx, cy, r, col):
    polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
             (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
             (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
             (cx - r * 0.28, cy - r * 0.28)], col)


def gift(x, y, w, h, col, ribbon):
    outlined_polygon([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], col, 4)
    rect(x + w / 2 - 6, y, 12, h, ribbon)
    rect(x, y + h / 2 - 6, w, 12, ribbon)
    ellipse(x + w / 2 - 14, y - 8, 15, 9, ribbon, -25)
    ellipse(x + w / 2 + 14, y - 8, 15, 9, ribbon, 25)


def pine(x, base, h, col):
    rect(x - 7, base - 26, 14, 30, ANTLER)
    for i, (ww, yy) in enumerate([(0.42, 0.0), (0.34, 0.30), (0.25, 0.58)]):
        top = base - h * (0.45 + 0.27 * i)
        bot = base - h * yy
        polygon([(x - h * ww, bot), (x + h * ww, bot), (x, top)], col)
    polygon([(x - h * 0.10, base - h * 0.86), (x + h * 0.10, base - h * 0.86),
             (x, base - h * 1.02)], SNOW)


def house(x, y, w, h):
    rect(x, y, w, h, HOUSE)
    polygon([(x - 14, y + 6), (x + w + 14, y + 6), (x + w / 2, y - h * 0.55)], ROOF)
    polygon([(x - 14, y + 6), (x + w + 14, y + 6), (x + w / 2, y - h * 0.55),
             (x + w / 2, y - h * 0.40), (x + w + 2, y - 2), (x - 2, y - 2)], SNOW)
    for wx in (x + w * 0.18, x + w * 0.62):
        rect(wx, y + h * 0.30, w * 0.20, h * 0.34, WINDOW)
        rect(wx + w * 0.09, y + h * 0.30, 3, h * 0.34, ROOF)
        rect(wx, y + h * 0.46, w * 0.20, 3, ROOF)


def draw():
    rng = random.Random(20261220)
    # ---- sky ----
    for yy in range(H):
        t = yy / H
        if t < 0.45:
            k = t / 0.45
            col = tuple(int(SKY_TOP[i] + (SKY_MID[i] - SKY_TOP[i]) * k) for i in range(3))
        else:
            k = (t - 0.45) / 0.55
            col = tuple(int(SKY_MID[i] + (SKY_LOW[i] - SKY_MID[i]) * k) for i in range(3))
        _span(0, W - 1, yy, col)
    for _ in range(150):
        x, y = rng.uniform(6, 1018), rng.uniform(6, 560)
        r = rng.uniform(1.2, 3.2)
        disc(x, y, r, (235, 240, 255))
    for x, y in [(120, 90), (470, 70), (700, 130), (905, 70), (330, 190), (600, 230)]:
        star(x, y, 11, (255, 244, 190))
    # moon, top right
    glow(888, 118, 120, (255, 240, 190), 0.35)
    disc(888, 118, 58, MOON)
    disc(866, 100, 11, (232, 218, 176))
    disc(904, 140, 8, (232, 218, 176))
    disc(892, 92, 6, (232, 218, 176))
    arc(888, 118, 58, 58, 0, 360, 5, INK)

    # ---- distant rooftops and pines ----
    house(28, 600, 150, 130)
    house(196, 622, 118, 108)
    house(636, 612, 132, 118)
    pine(352, 742, 250, PINE_D)
    pine(566, 748, 300, PINE_D)
    pine(60, 760, 210, PINE)
    pine(978, 756, 240, PINE)

    # ---- snow ground ----
    polygon([(0, 724), (180, 700), (420, 722), (660, 702), (880, 720),
             (1024, 706), (1024, 1024), (0, 1024)], SNOW)
    ellipse(300, 900, 330, 90, SNOW_SH)
    ellipse(820, 940, 300, 80, SNOW_SH)
    ellipse(520, 1010, 560, 90, SNOW)

    # warm lantern light pool on the snow (right, by the sleigh)
    glow(812, 812, 300, (255, 190, 90), 0.30)

    # ================= SLEIGH (right, waiting, loaded) =================
    # runners
    curve((668, 838), (830, 866), (986, 824), 13, INK)
    curve((668, 838), (830, 866), (986, 824), 8, GOLD)
    curve((668, 838), (640, 800), (668, 772), 12, INK)
    curve((668, 838), (640, 800), (668, 772), 7, GOLD)
    line(716, 790, 724, 842, 11, INK)
    line(716, 790, 724, 842, 6, GOLD)
    line(920, 786, 928, 838, 11, INK)
    line(920, 786, 928, 838, 6, GOLD)
    # gifts piled in the sleigh
    gift(742, 588, 96, 82, TEAL, GOLD)
    gift(828, 572, 88, 96, GREEN, RED)
    gift(782, 516, 84, 76, (146, 84, 180), GOLD)
    gift(902, 616, 70, 60, GOLD, RED)
    # sleigh body: big red curve with a curled front (left, toward reindeer)
    body = [(664, 700), (700, 768), (790, 800), (920, 796), (978, 742),
            (972, 668), (916, 700), (800, 716), (706, 712), (676, 660),
            (646, 664), (640, 706)]
    outlined_polygon(body, RED, 6)
    polygon([(700, 752), (800, 782), (916, 778), (958, 736), (920, 752),
             (800, 762), (724, 748)], RED_D)
    curve((664, 700), (800, 736), (972, 668), 12, GOLD)
    for x, y in [(740, 742), (820, 754), (900, 740)]:
        star(x, y, 13, GOLD)
    # lantern hanging on the sleigh front, clear of Santa
    line(620, 664, 620, 698, 6, INK)
    glow(620, 724, 74, (255, 200, 90), 0.55)
    outlined_polygon([(600, 698), (640, 698), (646, 750), (594, 750)], GOLD, 4)
    rect(608, 706, 24, 36, (255, 226, 140))
    disc(620, 724, 9, (255, 250, 210))

    # loose reins sagging from the harness toward the sleigh (drawn before
    # Santa so he stands in front of them, and before the reindeer)
    curve((470, 640), (590, 760), (672, 700), 9, INK)
    curve((470, 640), (590, 760), (672, 700), 5, RED_D)
    curve((452, 676), (580, 812), (664, 742), 9, INK)
    curve((452, 676), (580, 812), (664, 742), 5, (120, 70, 40))

    # ================= SANTA (standing, arms crossed, waiting) =================
    sx = 736  # centre x
    # legs and boots: one planted, one raised toward the reindeer, tapping
    line(sx + 28, 700, sx + 36, 800, 44, INK)
    line(sx + 28, 700, sx + 36, 800, 34, RED_D)
    line(sx - 28, 700, sx - 82, 758, 44, INK)
    line(sx - 28, 700, sx - 82, 758, 34, RED_D)
    outlined_polygon([(sx + 8, 796), (sx + 62, 796), (sx + 78, 828),
                      (sx + 6, 828), (sx + 6, 810)], BLACK, 4)
    outlined_polygon([(sx - 112, 744), (sx - 58, 752), (sx - 56, 784),
                      (sx - 118, 780), (sx - 120, 760)], BLACK, 4)
    # motion ticks by the tapping boot
    for dx, dy in [(-146, 724), (-152, 758), (-144, 792)]:
        line(sx + dx, dy, sx + dx - 22, dy - 6, 7, INK)
    # coat: big round belly
    outlined_ellipse(sx, 596, 96, 128, RED, 0, 6)
    ellipse(sx, 648, 80, 74, RED_D)
    ellipse(sx, 596, 96, 128, RED)  # restore top over shading edge
    rect(sx - 10, 500, 20, 210, WHITE)          # fur trim down the front
    rect(sx - 88, 636, 176, 34, BLACK)          # belt
    outlined_polygon([(sx - 24, 640), (sx + 24, 640), (sx + 24, 666),
                      (sx - 24, 666)], GOLD, 3)
    rect(sx - 10, 647, 20, 12, BLACK)
    arc(sx, 716, 88, 26, 15, 165, 16, WHITE)    # fur hem
    # arms crossed over the belly
    line(sx - 84, 540, sx + 62, 612, 52, INK)
    line(sx - 84, 540, sx + 62, 612, 42, RED)
    line(sx + 84, 540, sx - 62, 612, 52, INK)
    line(sx + 84, 540, sx - 62, 612, 42, RED_D)
    disc(sx + 66, 614, 21, WHITE)               # cuffs / mittens
    disc(sx - 66, 614, 21, WHITE)
    # pocket watch dangling from one mitten on its chain
    curve((sx + 66, 628), (sx + 96, 668), (sx + 88, 700), 5, GOLD)
    disc(sx + 88, 716, 27, INK)
    disc(sx + 88, 716, 22, GOLD)
    disc(sx + 88, 716, 17, WHITE)
    line(sx + 88, 716, sx + 88, 704, 5, INK)
    line(sx + 88, 716, sx + 98, 721, 5, INK)
    disc(sx + 88, 716, 3.5, RED)
    # head, beard, hat
    outlined_ellipse(sx, 452, 58, 54, SKIN, 0, 5)
    ellipse(sx, 502, 62, 58, WHITE)             # beard mass
    polygon([(sx - 58, 486), (sx + 58, 486), (sx + 30, 566), (sx, 584),
             (sx - 30, 566)], WHITE)
    ellipse(sx - 34, 478, 26, 16, WHITE, -18)   # moustache
    ellipse(sx + 34, 478, 26, 16, WHITE, 18)
    disc(sx, 466, 15, PINK)                    # nose
    line(sx - 42, 434, sx - 14, 442, 9, WHITE)  # brows slanted: impatient
    line(sx + 42, 434, sx + 14, 442, 9, WHITE)
    disc(sx - 27, 454, 6.5, INK)                # eyes glancing at reindeer
    disc(sx + 27, 454, 6.5, INK)
    disc(sx - 46, 468, 11, (248, 178, 168))     # cheeks
    disc(sx + 46, 468, 11, (248, 178, 168))
    # hat: a bent cone, tip flopping down to his left with the pompom
    polygon([(sx - 58, 428), (sx + 18, 338), (sx + 80, 326), (sx + 110, 386),
             (sx + 58, 428)], RED)
    polyline([(sx - 58, 428), (sx + 18, 338), (sx + 80, 326), (sx + 110, 386)], 6, INK)
    line(sx - 60, 426, sx + 60, 426, 34, INK)   # fur brim as a band
    line(sx - 60, 426, sx + 60, 426, 25, WHITE)
    disc(sx + 108, 396, 21, WHITE)              # pompom

    # ================= REINDEER (the star: fast asleep) =================
    # snow nest it has burrowed into
    ellipse(372, 846, 330, 84, SNOW_SH)
    ellipse(372, 828, 310, 78, SNOW)
    # gift used as a pillow, under the head (left)
    gift(84, 676, 150, 108, RED, GOLD)
    # candy cane tucked beside the pillow
    curve((258, 792), (258, 700), (300, 676), 20, WHITE)
    for t in (0.12, 0.34, 0.56, 0.78):
        x = 258 + 42 * t * t
        y = 792 - 116 * t
        line(x - 9, y + 6, x + 9, y - 6, 9, RED)
    # far legs sprawled in the snow (behind body)
    line(300, 800, 196, 862, 46, INK)
    line(300, 800, 196, 862, 36, BROWN_D)
    outlined_ellipse(182, 868, 34, 20, BLACK, 18, 4)
    line(520, 812, 636, 862, 46, INK)
    line(520, 812, 636, 862, 36, BROWN_D)
    outlined_ellipse(650, 866, 34, 20, BLACK, -14, 4)
    # one hind leg kicked up in its sleep, twitching (motion ticks);
    # kept clear of Santa so it reads as the reindeer's own leg
    line(536, 672, 596, 556, 52, INK)
    line(536, 672, 596, 556, 42, BROWN)
    line(596, 556, 572, 478, 46, INK)
    line(596, 556, 572, 478, 36, BROWN)
    outlined_ellipse(568, 462, 30, 22, BLACK, -12, 4)
    for dx, dy, ex, ey in [(612, 448, 638, 432), (620, 484, 648, 482),
                           (516, 438, 498, 412)]:
        line(dx, dy, ex, ey, 7, INK)
    # tail poking up
    outlined_ellipse(612, 612, 40, 26, CREAM, -38, 5)
    # body sprawled on its side, big and round
    outlined_ellipse(398, 706, 252, 158, BROWN, -7, 7)
    ellipse(372, 648, 210, 96, BROWN_L, -7)     # top light
    ellipse(398, 706, 252, 158, BROWN, -7)
    # pale belly turned up to the sky
    outlined_ellipse(410, 690, 168, 112, CREAM, -9, 5)
    ellipse(386, 656, 118, 66, (253, 238, 208), -9)
    # near front leg folded over the belly, hoof tucked
    line(300, 742, 392, 796, 48, INK)
    line(300, 742, 392, 796, 38, BROWN)
    outlined_ellipse(408, 800, 32, 20, BLACK, 10, 4)
    # near hind leg flopped out toward the viewer
    line(520, 786, 470, 880, 50, INK)
    line(520, 786, 470, 880, 40, BROWN)
    outlined_ellipse(466, 892, 36, 21, BLACK, 4, 4)

    # antlers (behind head), tangled in string lights
    for sgn, bx in [(-1, 196), (1, 268)]:
        polyline([(bx, 520), (bx + sgn * 26, 430), (bx + sgn * 58, 348)], 17, INK)
        polyline([(bx, 520), (bx + sgn * 26, 430), (bx + sgn * 58, 348)], 11, ANTLER)
        polyline([(bx + sgn * 14, 472), (bx + sgn * 66, 440), (bx + sgn * 96, 392)], 13, INK)
        polyline([(bx + sgn * 14, 472), (bx + sgn * 66, 440), (bx + sgn * 96, 392)], 8, ANTLER)
        polyline([(bx + sgn * 34, 410), (bx + sgn * 88, 392)], 12, INK)
        polyline([(bx + sgn * 34, 410), (bx + sgn * 88, 392)], 7, ANTLER)
        polyline([(bx + sgn * 48, 372), (bx + sgn * 30, 322)], 11, INK)
        polyline([(bx + sgn * 48, 372), (bx + sgn * 30, 322)], 6, ANTLER)
    # string lights wound round the antlers
    curve((128, 404), (232, 486), (352, 398), 5, INK)
    bulb_cols = [RED, GOLD, TEAL, (255, 130, 200), GREEN]
    for i, t in enumerate([0.06, 0.22, 0.38, 0.54, 0.70, 0.86, 0.97]):
        x = (1 - t) ** 2 * 128 + 2 * (1 - t) * t * 232 + t * t * 352
        y = (1 - t) ** 2 * 404 + 2 * (1 - t) * t * 486 + t * t * 398
        glow(x, y + 14, 30, bulb_cols[i % 5], 0.5)
        disc(x, y + 14, 11, INK)
        disc(x, y + 14, 8, bulb_cols[i % 5])
        disc(x - 3, y + 11, 3, WHITE)

    # head resting sideways on the gift pillow
    outlined_ellipse(232, 618, 118, 96, BROWN, -14, 7)
    ellipse(268, 668, 74, 52, CREAM, -14)       # cheek / jaw light
    # ear flopped down
    outlined_ellipse(322, 560, 46, 24, BROWN_D, 38, 5)
    ellipse(322, 560, 30, 13, PINK, 38)
    # muzzle pointing left, big glowing red nose
    outlined_ellipse(140, 652, 62, 48, MUZZLE, -10, 6)
    glow(96, 638, 86, (255, 70, 60), 0.55)
    outlined_ellipse(96, 638, 34, 30, RED, 0, 5)
    ellipse(84, 626, 13, 9, (255, 150, 140), -25)
    # snot bubble swelling from the nose: fast asleep
    disc(122, 596, 24, (190, 228, 250))
    arc(122, 596, 24, 24, 0, 360, 4, (110, 170, 215))
    disc(114, 588, 7, WHITE)
    # closed eye: one happy curved line, plus lashes
    arc(228, 606, 30, 22, 15, 165, 9, INK)
    for dx in (-22, 0, 22):
        line(228 + dx, 622, 228 + dx - 4, 636, 6, INK)
    # rosy cheek and a little drool from the mouth corner
    disc(196, 664, 20, (240, 160, 140))
    arc(150, 684, 26, 16, 10, 130, 7, INK)      # slack smiling mouth
    curve((168, 696), (176, 724), (168, 748), 8, (150, 205, 245))
    disc(168, 756, 9, (150, 205, 245))
    # stolen Santa hat worn as a nightcap, flopped over one antler
    polygon([(182, 548), (296, 520), (330, 428), (388, 448), (352, 526),
             (296, 560)], RED)
    polyline([(182, 548), (330, 428), (388, 448)], 6, INK)
    polyline([(188, 552), (242, 536), (298, 526)], 32, INK)   # fur band
    polyline([(188, 552), (242, 536), (298, 526)], 23, WHITE)
    disc(394, 458, 23, WHITE)

    # ---- harness: HALF ON ----
    # one red strap buckled tight round the chest, with bells
    arc(330, 706, 92, 150, -72, 96, 30, INK)
    arc(330, 706, 92, 150, -72, 96, 21, RED)
    outlined_polygon([(398, 596), (442, 606), (438, 646), (394, 636)], GOLD, 4)
    rect(410, 612, 16, 20, INK)
    for x, y in [(404, 700), (398, 768), (372, 826)]:
        disc(x, y, 17, INK)
        disc(x, y, 13, GOLD)
        line(x - 9, y + 5, x + 9, y + 5, 4, INK)
        disc(x - 4, y - 5, 4, WHITE)
    # the other strap undone: dangling off the belly into the snow, bells
    curve((492, 640), (586, 720), (560, 852), 26, INK)
    curve((492, 640), (586, 720), (560, 852), 17, RED)
    outlined_polygon([(532, 838), (578, 846), (574, 884), (528, 876)], GOLD, 4)
    rect(544, 850, 18, 22, SNOW)
    for x, y in [(548, 738), (572, 800)]:
        disc(x, y, 16, INK)
        disc(x, y, 12, GOLD)
        line(x - 8, y + 5, x + 8, y + 5, 4, INK)
        disc(x - 4, y - 5, 4, WHITE)
    # collar bell at the throat
    disc(330, 800, 20, INK)
    disc(330, 800, 15, GOLD)
    line(319, 806, 341, 806, 4, INK)
    # one loose rein sagging slack from the buckled strap to the sleigh
    # front: nobody is holding it, and it connects sleeper to sleigh
    curve((436, 614), (548, 752), (648, 690), 11, INK)
    curve((436, 614), (548, 752), (648, 690), 6, RED_D)
    curve((448, 652), (552, 806), (640, 742), 10, INK)
    curve((448, 652), (552, 806), (640, 742), 5, (120, 70, 40))

    # breath puffs drifting from the muzzle
    for x, y, r in [(64, 700, 13), (44, 736, 18), (30, 780, 24)]:
        disc(x, y, r, (226, 238, 252))
        arc(x, y, r, r, 0, 360, 3, (178, 200, 232))

    # ---- foreground: falling snow, sparkles, a small gift left behind ----
    gift(120, 900, 74, 58, TEAL, PINK)
    for _ in range(240):
        x, y = rng.uniform(4, 1020), rng.uniform(4, 1016)
        disc(x, y, rng.uniform(1.6, 4.2), WHITE)
    for x, y in [(180, 880), (560, 920), (700, 880), (940, 900), (420, 960)]:
        star(x, y, 9, WHITE)


def downscale():
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
    return out


def write_png(path, pixels):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    pixels = downscale()
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    write_png(out, pixels)


if __name__ == "__main__":
    main()
