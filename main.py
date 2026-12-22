#!/usr/bin/env python3
"""Corgi Astronaut Slurping Ramen in Zero Gravity.

Pure-stdlib Python 3.13 program. Draws one original 1024x1024 picture with a
hand-rolled rasteriser (filled circles, ellipses, polygons, rounded rects,
thick lines) and a hand-rolled PNG encoder (zlib + struct, no PIL/numpy).

Scene: a cheerful corgi in a tiny astronaut suit floats in zero gravity
beside a round spaceship window overlooking Earth, slurping instant ramen
with chopsticks while one noodle escapes and floats away.

Deterministic: fixed seed, no network, no clock, no randomness at run time
beyond the seeded star field.
"""

import math
import os
import random
import struct
import zlib

W = 1024
H = 1024
OUT = "/output/entry.png"


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.pix = bytearray(w * h * 3)

    def _idx(self, x, y):
        return (y * self.w + x) * 3

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = self._idx(x, y)
            self.pix[i] = c[0]
            self.pix[i + 1] = c[1]
            self.pix[i + 2] = c[2]

    def blend(self, x, y, c, a):
        """Blend colour c over the pixel with alpha a (0..1)."""
        if 0 <= x < self.w and 0 <= y < self.h and a > 0:
            if a >= 1.0:
                self.set(x, y, c)
                return
            i = self._idx(x, y)
            self.pix[i] = int(self.pix[i] * (1 - a) + c[0] * a)
            self.pix[i + 1] = int(self.pix[i + 1] * (1 - a) + c[1] * a)
            self.pix[i + 2] = int(self.pix[i + 2] * (1 - a) + c[2] * a)

    def hline(self, x0, x1, y, c, a=1.0):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w - 1, int(x1))
        for x in range(x0, x1 + 1):
            self.blend(x, y, c, a)

    def vgrad(self, top, bottom):
        for y in range(self.h):
            t = y / max(1, self.h - 1)
            c = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
            self.hline(0, self.w - 1, y, c)

    def disc(self, cx, cy, r, c, a=1.0):
        self.ellipse(cx, cy, r, r, c, a)

    def ellipse(self, cx, cy, rx, ry, c, a=1.0):
        if rx <= 0 or ry <= 0:
            return
        x0 = max(0, int(cx - rx))
        x1 = min(self.w - 1, int(cx + rx))
        y0 = max(0, int(cy - ry))
        y1 = min(self.h - 1, int(cy + ry))
        for y in range(y0, y1 + 1):
            dy = (y - cy) / ry
            rem = 1.0 - dy * dy
            if rem < 0:
                continue
            dx = rx * math.sqrt(rem)
            self.hline(cx - dx, cx + dx, y, c, a)

    def ring(self, cx, cy, r_out, r_in, c, a=1.0):
        x0 = max(0, int(cx - r_out))
        x1 = min(self.w - 1, int(cx + r_out))
        y0 = max(0, int(cy - r_out))
        y1 = min(self.h - 1, int(cy + r_out))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                d = math.hypot(x - cx, y - cy)
                if r_in <= d <= r_out:
                    self.blend(x, y, c, a)

    def poly(self, pts, c, a=1.0):
        n = len(pts)
        if n < 3:
            return
        ymin = max(0, int(min(p[1] for p in pts)))
        ymax = min(self.h - 1, int(max(p[1] for p in pts)))
        for y in range(ymin, ymax + 1):
            xs = []
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    t = (y - y0) / (y1 - y0)
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.hline(xs[i], xs[i + 1], y, c, a)

    def rrect(self, x0, y0, x1, y1, r, c, a=1.0):
        self.poly(
            [(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r),
             (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r)],
            c, a)
        self.disc(x0 + r, y0 + r, r, c, a)
        self.disc(x1 - r, y0 + r, r, c, a)
        self.disc(x0 + r, y1 - r, r, c, a)
        self.disc(x1 - r, y1 - r, r, c, a)

    def line(self, x0, y0, x1, y1, width, c, a=1.0):
        dx = x1 - x0
        dy = y1 - y0
        dist = math.hypot(dx, dy)
        steps = max(1, int(dist * 1.2))
        rad = width / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.disc(x0 + dx * t, y0 + dy * t, rad, c, a)

    def curve(self, pts, width, c, a=1.0):
        """Smooth-ish polyline through pts (Catmull-Rom sampling)."""
        if len(pts) < 2:
            return
        ext = [pts[0]] + pts + [pts[-1]]
        for i in range(len(ext) - 3):
            p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
            for s in range(21):
                t = s / 20.0
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                           + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t * t
                           + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t * t * t)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                           + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t * t
                           + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t * t * t)
                self.disc(x, y, width / 2.0, c, a)


# ---------------------------------------------------------------- font
# 5x7 bitmap font, rows as 5-char strings.
FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11111", "00010", "00100", "00010", "00001", "10001", "01110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    "-": ["00000", "00000", "00000", "01110", "00000", "00000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text(cv, x, y, text, scale, color):
    cx = x
    for ch in text:
        glyph = FONT.get(ch.upper(), FONT[" "])
        for row_i, row in enumerate(glyph):
            for col_i, bit in enumerate(row):
                if bit == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            cv.set(cx + col_i * scale + dx,
                                   y + row_i * scale + dy, color)
        cx += 6 * scale


def text_width(text, scale):
    return len(text) * 6 * scale - scale


# ---------------------------------------------------------------- colours
SPACE_TOP = (10, 14, 42)
SPACE_BOT = (38, 20, 66)
STAR = (255, 255, 255)
NEBULA1 = (88, 60, 160)
NEBULA2 = (40, 90, 150)
RING = (214, 219, 228)
RING_DARK = (138, 143, 153)
BOLT = (96, 101, 114)
EARTH_DEEP = (28, 79, 158)
EARTH_BLUE = (47, 127, 224)
EARTH_LIGHT = (96, 178, 245)
LAND = (76, 175, 80)
LAND2 = (124, 192, 67)
CLOUD = (255, 255, 255)
CORGI = (232, 163, 76)
CORGI_DARK = (201, 128, 44)
CORGI_CREAM = (255, 247, 234)
SUIT = (242, 245, 247)
SUIT_SHADE = (205, 214, 222)
TRIM = (255, 122, 26)
PANEL = (191, 227, 255)
DARK = (43, 43, 43)
NOSE = (32, 32, 32)
TONGUE = (244, 114, 140)
MOUTH = (120, 40, 48)
BOWL = (210, 60, 46)
BOWL_DARK = (160, 38, 30)
BROTH = (247, 183, 51)
NOODLE = (255, 210, 62)
NOODLE_DARK = (230, 170, 30)
STICK = (139, 90, 43)
GLASS = (159, 216, 255)
BLUSH = (244, 150, 150)
CAPTION = (255, 224, 130)


# ---------------------------------------------------------------- scene
def draw_stars(cv, rng):
    # soft nebula blobs first (under the stars)
    for (x, y, r, c) in [(180, 180, 190, NEBULA1), (850, 850, 210, NEBULA2),
                         (120, 880, 150, NEBULA1), (900, 120, 140, NEBULA2)]:
        cv.disc(x, y, r, c, 0.16)
    for _ in range(260):
        x = rng.randint(0, W - 1)
        y = rng.randint(0, H - 1)
        # keep the window area and the caption band mostly clear
        if (x - 770) ** 2 + (y - 330) ** 2 < 230 ** 2:
            continue
        if y > 940:
            continue
        r = rng.choice([1, 1, 1, 2, 2, 3])
        b = rng.choice([180, 220, 255])
        cv.disc(x, y, r, (b, b, min(255, b + 10)), 0.9)
    # a few sparkle crosses
    for _ in range(14):
        x = rng.randint(30, W - 30)
        y = rng.randint(30, 900)
        if (x - 770) ** 2 + (y - 330) ** 2 < 240 ** 2:
            continue
        s = rng.choice([5, 6, 8])
        cv.line(x - s, y, x + s, y, 1, STAR, 0.85)
        cv.line(x, y - s, x, y + s, 1, STAR, 0.85)


def draw_window(cv):
    cx, cy = 770, 330
    # outer hull ring
    cv.disc(cx, cy, 225, RING_DARK)
    cv.disc(cx, cy, 214, RING)
    cv.ring(cx, cy, 214, 196, (176, 182, 194))
    # glass / space seen through the window
    cv.disc(cx, cy, 196, (8, 12, 34))
    # Earth, low in the window so the curve reads clearly
    ex, ey, er = 770, 400, 168
    cv.disc(ex, ey, er, EARTH_DEEP)
    cv.disc(ex - 12, ey - 14, er - 8, EARTH_BLUE)
    # continents
    cv.ellipse(ex - 70, ey - 55, 62, 34, LAND)
    cv.ellipse(ex - 30, ey - 40, 40, 22, LAND2)
    cv.ellipse(ex + 55, ey + 25, 66, 30, LAND)
    cv.ellipse(ex + 95, ey + 5, 30, 18, LAND2)
    cv.ellipse(ex - 95, ey + 60, 44, 20, LAND)
    cv.ellipse(ex + 10, ey + 85, 52, 22, LAND2)
    cv.ellipse(ex - 15, ey - 95, 34, 18, LAND)
    # polar cap + atmosphere glow
    cv.ellipse(ex - 5, ey - er + 22, 62, 20, (235, 245, 255))
    cv.ring(ex, ey, er + 4, er, EARTH_LIGHT, 0.55)
    cv.ring(ex, ey, er + 10, er + 4, EARTH_LIGHT, 0.18)
    # clouds
    for (ccx, ccy, rx, ry) in [(ex - 60, ey - 20, 52, 10), (ex + 30, ey - 70, 58, 9),
                               (ex + 70, ey + 55, 46, 9), (ex - 40, ey + 40, 60, 10),
                               (ex + 5, ey + 5, 40, 8)]:
        cv.ellipse(ccx, ccy, rx, ry, CLOUD, 0.75)
    # window glass shine
    cv.ellipse(cx - 70, cy - 95, 66, 26, (255, 255, 255), 0.16)
    cv.ellipse(cx - 95, cy - 60, 26, 44, (255, 255, 255), 0.16)
    # bolts around the ring
    for k in range(12):
        a = math.radians(k * 30 + 15)
        bx = cx + 205 * math.cos(a)
        by = cy + 205 * math.sin(a)
        cv.disc(bx, by, 7, BOLT)
        cv.disc(bx - 2, by - 2, 2, (200, 205, 215))


def draw_corgi(cv):
    # ---- backpack / life-support pack behind the body (left side)
    cv.rrect(180, 560, 268, 760, 26, (226, 232, 238))
    cv.rrect(192, 572, 256, 748, 18, SUIT_SHADE)
    cv.disc(224, 610, 26, (120, 200, 240))          # oxygen tank cap
    cv.disc(224, 660, 16, TRIM)
    cv.disc(224, 710, 16, (90, 190, 120))
    # hose from pack to helmet
    cv.curve([(250, 600), (290, 520), (320, 470), (330, 430)], 14, (200, 210, 220))

    # ---- tail (stubby corgi tail, wagging up)
    cv.ellipse(240, 700, 34, 20, CORGI_CREAM)
    cv.ellipse(228, 686, 22, 14, CORGI)

    # ---- body / suit torso
    cv.ellipse(390, 660, 150, 130, SUIT)            # torso
    cv.ellipse(390, 690, 118, 96, CORGI_CREAM)      # belly patch
    # suit trim: thin orange belt stripe + chest panel
    cv.ellipse(390, 648, 148, 18, TRIM, 0.95)
    cv.rrect(340, 600, 440, 660, 14, PANEL)
    cv.disc(390, 630, 14, TRIM)
    cv.disc(390, 630, 6, (255, 255, 255))
    # little mission patch on the chest
    cv.disc(350, 625, 12, (255, 210, 62))
    cv.disc(430, 625, 12, (210, 60, 46))

    # ---- back legs (floating, kicked out happily)
    cv.ellipse(300, 780, 52, 26, SUIT)
    cv.ellipse(480, 780, 52, 26, SUIT)
    cv.ellipse(288, 792, 30, 16, CORGI_CREAM)       # hind paws
    cv.ellipse(492, 792, 30, 16, CORGI_CREAM)

    # ---- head (inside the helmet bubble)
    hx, hy = 400, 430
    # ears
    cv.poly([(330, 330), (352, 258), (392, 316)], CORGI)
    cv.poly([(470, 330), (448, 258), (408, 316)], CORGI)
    cv.poly([(344, 322), (356, 276), (380, 312)], CORGI_DARK)
    cv.poly([(456, 322), (444, 276), (420, 312)], CORGI_DARK)
    # skull + cheeks
    cv.ellipse(hx, hy, 108, 96, CORGI)
    cv.ellipse(hx, hy + 42, 78, 52, CORGI_CREAM)    # white muzzle / cheeks
    cv.ellipse(hx - 62, hy + 18, 34, 40, CORGI_CREAM)
    cv.ellipse(hx + 62, hy + 18, 34, 40, CORGI_CREAM)
    # forehead blaze
    cv.poly([(hx - 16, hy - 92), (hx + 16, hy - 92), (hx + 8, hy - 30),
             (hx, hy - 52), (hx - 8, hy - 30)], CORGI_CREAM)
    # eyes: happy closed arcs (upside-down U) + sparkle dots
    cv.line(hx - 62, hy - 18, hx - 30, hy - 18, 7, DARK)
    cv.line(hx + 30, hy - 18, hx + 62, hy - 18, 7, DARK)
    cv.disc(hx - 46, hy - 26, 4, (255, 255, 255))
    cv.disc(hx + 46, hy - 26, 4, (255, 255, 255))
    # blush
    cv.ellipse(hx - 78, hy + 22, 18, 10, BLUSH, 0.85)
    cv.ellipse(hx + 78, hy + 22, 18, 10, BLUSH, 0.85)
    # nose + open slurping mouth
    cv.ellipse(hx, hy + 22, 20, 14, NOSE)
    cv.disc(hx - 7, hy + 16, 4, (255, 255, 255), 0.7)
    cv.ellipse(hx, hy + 62, 34, 24, MOUTH)          # open mouth
    cv.ellipse(hx, hy + 70, 22, 12, TONGUE)         # tongue
    # noodle strand diving into the mouth
    cv.curve([(hx + 6, hy + 58), (hx + 30, hy + 90), (hx + 60, hy + 108),
              (hx + 96, hy + 112)], 8, NOODLE)
    cv.curve([(hx + 2, hy + 60), (hx + 26, hy + 94), (hx + 58, hy + 114),
              (hx + 92, hy + 116)], 5, NOODLE_DARK)

    # ---- helmet bubble over the head
    cv.disc(hx, hy - 6, 152, GLASS, 0.16)
    cv.ring(hx, hy - 6, 154, 144, (235, 244, 252), 0.95)
    cv.ring(hx, hy - 6, 144, 140, (180, 200, 215), 0.6)
    # helmet shine
    cv.ellipse(hx - 78, hy - 92, 52, 22, (255, 255, 255), 0.35)
    cv.ellipse(hx - 105, hy - 40, 16, 40, (255, 255, 255), 0.22)
    # helmet base / neck seal: flattened collar, orange-rimmed, sitting
    # below the chin (a full circle ring would cut across the face)
    cv.ellipse(hx, hy + 108, 130, 26, SUIT_SHADE)
    cv.ellipse(hx, hy + 106, 124, 23, TRIM)
    cv.ellipse(hx, hy + 106, 116, 18, SUIT)

    # ---- front paws holding the chopsticks + ramen cup
    # cup (red instant-ramen cup) floating at chest height, right side
    cup_cx, cup_cy = 585, 700
    cv.poly([(cup_cx - 62, cup_cy - 46), (cup_cx + 62, cup_cy - 46),
             (cup_cx + 44, cup_cy + 66), (cup_cx - 44, cup_cy + 66)], BOWL)
    cv.ellipse(cup_cx, cup_cy - 46, 62, 16, BOWL_DARK)
    cv.ellipse(cup_cx, cup_cy - 46, 54, 12, BROTH)
    # cup label band + tiny logo
    cv.poly([(cup_cx - 58, cup_cy - 8), (cup_cx + 58, cup_cy - 8),
             (cup_cx + 52, cup_cy + 26), (cup_cx - 52, cup_cy + 26)], CORGI_CREAM)
    cv.disc(cup_cx, cup_cy + 9, 11, BOWL)
    cv.disc(cup_cx, cup_cy + 9, 5, (255, 255, 255))
    # steam curls above the cup
    cv.curve([(cup_cx - 18, cup_cy - 58), (cup_cx - 30, cup_cy - 84),
              (cup_cx - 12, cup_cy - 106), (cup_cx - 24, cup_cy - 128)], 6,
             (255, 255, 255), 0.55)
    cv.curve([(cup_cx + 16, cup_cy - 58), (cup_cx + 30, cup_cy - 82),
              (cup_cx + 12, cup_cy - 104), (cup_cx + 26, cup_cy - 126)], 6,
             (255, 255, 255), 0.55)
    # noodles piled in the cup
    cv.curve([(cup_cx - 40, cup_cy - 50), (cup_cx - 20, cup_cy - 66),
              (cup_cx + 2, cup_cy - 52), (cup_cx + 24, cup_cy - 66),
              (cup_cx + 42, cup_cy - 50)], 7, NOODLE)
    cv.curve([(cup_cx - 30, cup_cy - 58), (cup_cx - 8, cup_cy - 72),
              (cup_cx + 16, cup_cy - 58), (cup_cx + 34, cup_cy - 68)], 5, NOODLE_DARK)

    # chopsticks: from the paws, crossing, tips pinching noodles
    cv.line(470, 640, 610, 560, 9, STICK)
    cv.line(486, 668, 624, 592, 9, STICK)
    cv.disc(610, 560, 6, (60, 38, 18))
    cv.disc(624, 592, 6, (60, 38, 18))
    # noodles pinched between the chopstick tips, rising to the mouth
    cv.curve([(612, 566), (560, 540), (520, 520), (486, 500)], 8, NOODLE)
    cv.curve([(620, 594), (566, 566), (528, 542), (492, 516)], 6, NOODLE_DARK)
    # paws gripping the chopsticks
    cv.ellipse(472, 648, 34, 26, SUIT)
    cv.ellipse(488, 676, 32, 24, SUIT)
    cv.ellipse(466, 652, 20, 14, CORGI_CREAM)
    cv.ellipse(482, 680, 18, 13, CORGI_CREAM)


def draw_escape_noodle(cv):
    """The one noodle that got away: a long wavy strand floating off to
    the upper LEFT, into open space (never across the window/Earth),
    with a droplet and a couple of stray bits."""
    cv.curve([(330, 430), (280, 360), (220, 330), (160, 280),
              (110, 240), (70, 190)], 9, NOODLE)
    cv.curve([(330, 434), (280, 364), (220, 334), (160, 284),
              (110, 244), (70, 194)], 4, NOODLE_DARK)
    cv.disc(62, 182, 7, NOODLE)
    cv.disc(120, 300, 5, BROTH)
    cv.disc(240, 380, 5, NOODLE)
    # a droplet of broth escaping too
    cv.ellipse(150, 350, 10, 14, BROTH)
    cv.disc(147, 346, 3, (255, 255, 255), 0.8)
    # a few more floating noodle bits near the corgi
    cv.curve([(300, 470), (330, 450), (360, 462)], 6, NOODLE)
    cv.curve([(250, 380), (275, 366), (300, 376)], 6, NOODLE)
    cv.disc(315, 340, 4, BROTH)


def draw_caption(cv):
    text = "ZERO-G RAMEN TIME!"
    scale = 4
    w = text_width(text, scale)
    x = (W - w) // 2
    y = 956
    # soft shadow plate
    cv.rrect(x - 18, y - 12, x + w + 18, y + 7 * scale + 12, 16, (6, 8, 24), 0.65)
    draw_text(cv, x, y, text, scale, CAPTION)


# ---------------------------------------------------------------- png
def chunk(typ, data):
    c = struct.pack(">I", len(data)) + typ + data
    c += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
    return c


def write_png(cv, path):
    raw = bytearray()
    for y in range(cv.h):
        raw.append(0)  # filter: none
        raw += cv.pix[y * cv.w * 3:(y + 1) * cv.w * 3]
    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n"
    data += chunk(b"IHDR", ihdr)
    data += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    data += chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


def main():
    rng = random.Random(20261223)
    cv = Canvas(W, H)
    cv.vgrad(SPACE_TOP, SPACE_BOT)
    draw_stars(cv, rng)
    draw_window(cv)
    draw_corgi(cv)
    draw_escape_noodle(cv)
    draw_caption(cv)
    n = write_png(cv, OUT)
    print(f"wrote {OUT}: {n} bytes, {W}x{H}")


if __name__ == "__main__":
    main()
