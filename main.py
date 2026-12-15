#!/usr/bin/env python3
"""Deny Everything: The Golden Retriever Sofa Cushion Contest.

Pure-stdlib editorial cartoon renderer. Draws a golden retriever sitting
proudly on a throne of exploded sofa-cushion fluff, one paw raised in a
"wasn't me" gesture, speech bubble reading "IT CAME LIKE THIS.", with a
trail of paw prints in the fluff leading straight to the culprit.

Everything is drawn with a small hand-written rasterizer (scanline polygon
and ellipse fills, thick polyline strokes, flattened beziers, a stroke
font) at 2x supersampling, box-downscaled for anti-aliasing, and encoded
as PNG with zlib + struct. No third-party modules.
"""

import math
import os
import struct
import sys
import zlib

SIZE = 1024
SS = 2  # supersample factor

# ---------------------------------------------------------------- palette
INK = (62, 38, 26)          # dark brown outline
WALL = (250, 238, 214)      # warm cream
WALL_BAND = (244, 228, 196)
FLOOR = (198, 140, 90)
FLOOR_LINE = (168, 112, 68)
RUG = (166, 52, 48)
RUG_RING = (222, 120, 96)
TEAL_DARK = (10, 74, 86)
TEAL = (16, 112, 126)
TEAL_LIGHT = (34, 142, 152)
TEAL_PALE = (66, 168, 170)
HOLE = (7, 42, 50)
GOLD = (233, 166, 62)
GOLD_LIGHT = (247, 198, 100)
GOLD_DARK = (198, 122, 40)
CREAM_FUR = (255, 233, 192)
FLUFF = (255, 252, 246)
FLUFF_SHADE = (198, 216, 230)
FLUFF_DEEP = (148, 176, 198)
RED = (214, 58, 48)
PAD = (178, 94, 86)
WHITE = (255, 255, 255)


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, size=SIZE, ss=SS):
        self.size = size
        self.ss = ss
        self.w = size * ss
        self.h = size * ss
        self.buf = bytearray(self.w * self.h * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        n = x1 - x0 + 1
        i = (y * self.w + x0) * 3
        self.buf[i:i + n * 3] = bytes(color) * n

    def fill_rect(self, x0, y0, x1, y1, color):
        s = self.ss
        for y in range(int(y0 * s), int(y1 * s) + 1):
            self._span(y, int(x0 * s), int(x1 * s), color)

    def fill_poly(self, pts, color):
        s = self.ss
        P = [(x * s, y * s) for x, y in pts]
        ys = [p[1] for p in P]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(self.h - 1, int(math.ceil(max(ys))))
        n = len(P)
        for y in range(y_lo, y_hi + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1 = P[i]
                x2, y2 = P[(i + 1) % n]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])), color)

    def fill_ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        if rot:
            pts = ellipse_pts(cx, cy, rx, ry, rot, 56)
            self.fill_poly(pts, color)
            return
        s = self.ss
        cy_s, ry_s = cy * s, ry * s
        y_lo = max(0, int(math.floor(cy_s - ry_s)))
        y_hi = min(self.h - 1, int(math.ceil(cy_s + ry_s)))
        for y in range(y_lo, y_hi + 1):
            t = (y + 0.5 - cy_s) / ry_s
            if abs(t) >= 1.0:
                continue
            dx = rx * s * math.sqrt(1.0 - t * t)
            self._span(y, int(math.ceil(cx * s - dx)), int(math.floor(cx * s + dx)), color)

    def stamp(self, cx, cy, r, color):
        self.fill_ellipse(cx, cy, r, r, color)

    def stroke(self, pts, width, color, closed=False):
        """Thick polyline with round caps/joins, stamped along segments."""
        r = width / 2.0
        seq = list(pts)
        if closed and len(seq) > 2:
            seq = seq + [seq[0]]
        step = max(1.5, r * 0.45)
        for i in range(len(seq) - 1):
            x1, y1 = seq[i]
            x2, y2 = seq[i + 1]
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(dist / step))
            for k in range(steps + 1):
                t = k / steps
                self.stamp(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color)
        if len(seq) == 1:
            self.stamp(seq[0][0], seq[0][1], r, color)

    def shape(self, pts, fill, ink=INK, width=7):
        self.fill_poly(pts, fill)
        if ink is not None:
            self.stroke(pts, width, ink, closed=True)

    def ellipse(self, cx, cy, rx, ry, fill, ink=INK, width=7, rot=0.0):
        self.fill_ellipse(cx, cy, rx, ry, fill, rot)
        if ink is not None:
            self.stroke(ellipse_pts(cx, cy, rx, ry, rot, 72), width, ink, closed=True)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color):
        n = max(8, int(abs(a1 - a0) / 6))
        pts = []
        for i in range(n + 1):
            a = math.radians(a0 + (a1 - a0) * i / n)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.stroke(pts, width, color)

    def downscale_png(self):
        """Box-downscale the supersampled buffer and return PNG bytes."""
        s, size, w = self.ss, self.size, self.w
        buf = self.buf
        raw = bytearray()
        if s == 2:
            for y in range(size):
                raw.append(0)
                r0 = (2 * y) * w * 3
                r1 = (2 * y + 1) * w * 3
                row = bytearray(size * 3)
                for x in range(size):
                    i0 = r0 + 6 * x
                    i1 = r1 + 6 * x
                    j = 3 * x
                    row[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
                    row[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
                    row[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
                raw += row
        else:
            for y in range(size):
                raw.append(0)
                raw += buf[y * w * 3:(y + 1) * w * 3]

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
                + chunk(b"IEND", b""))


# ---------------------------------------------------------------- geometry
def ellipse_pts(cx, cy, rx, ry, rot=0.0, n=64, a0=0.0, a1=360.0):
    cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    return pts


def rrect_pts(x0, y0, x1, y1, r, n=10):
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                       (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def bezier(p0, p1, p2, p3, n=28):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def smooth_closed(pts, n=10):
    """Catmull-Rom spline through pts, closed."""
    out = []
    m = len(pts)
    for i in range(m):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % m], pts[(i + 2) % m]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * ((2 * p1[d]) + (-p0[d] + p2[d]) * t
                       + (2 * p0[d] - 5 * p1[d] + 4 * p2[d] - p3[d]) * t2
                       + (-p0[d] + 3 * p1[d] - 3 * p2[d] + p3[d]) * t3)
                for d in (0, 1)))
    return out


def rot_pts(pts, cx, cy, deg):
    cr, sr = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [(cx + (x - cx) * cr - (y - cy) * sr,
             cy + (x - cx) * sr + (y - cy) * cr) for x, y in pts]


# ---------------------------------------------------------------- stroke font
def _arc_glyph(cx, cy, rx, ry, a0, a1, n=14):
    return [[(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
              cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
             for i in range(n + 1)]]


GLYPHS = {
    "A": [[(0, 1), (0.31, 0), (0.62, 1)], [(0.13, 0.62), (0.49, 0.62)]],
    "C": _arc_glyph(0.33, 0.5, 0.30, 0.5, -52, -308),
    "E": [[(0.58, 0), (0, 0), (0, 1), (0.58, 1)], [(0, 0.5), (0.46, 0.5)]],
    "H": [[(0, 0), (0, 1)], [(0.62, 0), (0.62, 1)], [(0, 0.5), (0.62, 0.5)]],
    "I": [[(0.31, 0), (0.31, 1)], [(0.07, 0), (0.55, 0)], [(0.07, 1), (0.55, 1)]],
    "K": [[(0, 0), (0, 1)], [(0.58, 0), (0.02, 0.52)], [(0.17, 0.38), (0.60, 1)]],
    "L": [[(0, 0), (0, 1), (0.58, 1)]],
    "M": [[(0, 1), (0, 0), (0.31, 0.55), (0.62, 0), (0.62, 1)]],
    "S": [[(0.55, 0.14), (0.36, 0.01), (0.13, 0.07), (0.05, 0.27), (0.17, 0.44),
           (0.44, 0.55), (0.58, 0.72), (0.50, 0.92), (0.28, 1.0), (0.06, 0.90)]],
    "T": [[(0, 0), (0.62, 0)], [(0.31, 0), (0.31, 1)]],
    "!": [[(0.31, 0), (0.31, 0.68)]],
}


def draw_text(cv, text, cx, top, height, color=INK, width=10.5):
    advance = height * 0.66
    total = advance * len(text) - height * 0.14
    x = cx - total / 2.0
    for ch in text:
        if ch == ".":
            cv.stamp(x + height * 0.26, top + height * 0.94, width * 0.62, color)
        elif ch == "!":
            for line in GLYPHS["!"]:
                cv.stroke([(x + px * height * 0.84, top + py * height) for px, py in line],
                          width, color)
            cv.stamp(x + height * 0.26, top + height * 0.94, width * 0.62, color)
        elif ch in GLYPHS:
            for line in GLYPHS[ch]:
                cv.stroke([(x + px * height * 0.84, top + py * height) for px, py in line],
                          width, color)
        x += advance


# ---------------------------------------------------------------- set pieces
def puff(cv, cx, cy, r):
    """One cloud of cushion stuffing: ink outline, white body, shade curl."""
    cv.fill_ellipse(cx, cy, r, r * 0.86, INK)
    cv.fill_ellipse(cx, cy - r * 0.07, r - 5, (r - 5) * 0.86, FLUFF)
    cv.arc(cx + r * 0.08, cy + r * 0.10, r * 0.62, r * 0.48, 25, 150, 5, FLUFF_SHADE)
    cv.arc(cx - r * 0.30, cy - r * 0.28, r * 0.30, r * 0.22, 180, 330, 4, FLUFF_SHADE)


def puff_cluster(cv, lobes, shade=True):
    """A merged mass of stuffing: ink lobes first, then white lobes inset,
    so only the scalloped outer outline survives (no pile-of-eggs look)."""
    for cx, cy, r in lobes:
        cv.fill_ellipse(cx, cy, r, r * 0.88, INK)
    for cx, cy, r in lobes:
        cv.fill_ellipse(cx, cy - r * 0.08, r - 6, (r - 6) * 0.88, FLUFF)
    if shade:
        for cx, cy, r in lobes[::2]:
            cv.arc(cx + r * 0.10, cy + r * 0.16, r * 0.58, r * 0.44, 30, 145, 5, FLUFF_SHADE)
        for cx, cy, r in lobes[1::3]:
            cv.arc(cx - r * 0.28, cy - r * 0.30, r * 0.30, r * 0.22, 185, 325, 4, FLUFF_SHADE)


def feather(cv, cx, cy, length, angle):
    pts = []
    for i in range(21):
        t = i / 20
        wdt = math.sin(math.pi * t) * length * 0.15
        pts.append((cx + (t - 0.5) * length, cy - wdt))
    for i in range(20, -1, -1):
        t = i / 20
        wdt = math.sin(math.pi * t) * length * 0.15
        pts.append((cx + (t - 0.5) * length, cy + wdt))
    pts = rot_pts(pts, cx, cy, angle)
    cv.shape(pts, FLUFF, INK, 4)
    spine = rot_pts([(cx - length * 0.55, cy), (cx + length * 0.5, cy)], cx, cy, angle)
    cv.stroke(spine, 4, FLUFF_DEEP)
    for t in (0.25, 0.45, 0.65, 0.82):
        bx = cx + (t - 0.5) * length
        wdt = math.sin(math.pi * t) * length * 0.13
        for sgn in (-1, 1):
            barb = rot_pts([(bx, cy), (bx + length * 0.16, cy + sgn * wdt)], cx, cy, angle)
            cv.stroke(barb, 3.5, FLUFF_SHADE)


def paw_print(cv, cx, cy, s, angle, color):
    pad = ellipse_pts(cx, cy + s * 0.25, s * 0.52, s * 0.40, 0, 32)
    cv.fill_poly(rot_pts(pad, cx, cy, angle), color)
    for dx, dy in ((-0.62, -0.42), (-0.22, -0.62), (0.22, -0.62), (0.62, -0.42)):
        tx, ty = cx + dx * s, cy + dy * s
        toe = ellipse_pts(tx, ty, s * 0.20, s * 0.27, 0, 24)
        cv.fill_poly(rot_pts(toe, cx, cy, angle), color)


def heart(cv, cx, cy, s, color):
    pts = (bezier((cx, cy + s * 0.9), (cx - s * 1.5, cy - s * 0.1),
                  (cx - s * 0.7, cy - s * 1.1), (cx, cy - s * 0.35))
           + bezier((cx, cy - s * 0.35), (cx + s * 0.7, cy - s * 1.1),
                    (cx + s * 1.5, cy - s * 0.1), (cx, cy + s * 0.9)))
    cv.shape(pts, color, INK, 5)


# ---------------------------------------------------------------- the scene
def draw():
    cv = Canvas()

    # --- room: cream wall with soft bands, baseboard, plank floor, rug
    cv.fill_rect(0, 0, SIZE, 838, WALL)
    for x in range(0, SIZE, 128):
        cv.fill_rect(x, 0, x + 56, 838, WALL_BAND)
    cv.fill_rect(0, 800, SIZE, 838, (238, 220, 190))
    cv.stroke([(0, 800), (SIZE, 800)], 6, INK)
    cv.fill_rect(0, 838, SIZE, SIZE, FLOOR)
    for y in (884, 932, 980):
        cv.stroke([(0, y), (SIZE, y)], 5, FLOOR_LINE)
    for x, y in ((180, 838), (560, 838), (880, 838), (340, 884), (740, 884),
                 (120, 932), (500, 932), (900, 932), (300, 980), (680, 980)):
        cv.stroke([(x, y), (x, y + 46)], 5, FLOOR_LINE)
    cv.ellipse(512, 932, 452, 96, RUG, INK, 7)
    cv.stroke(ellipse_pts(512, 932, 404, 74, 0, 72), 6, RUG_RING, closed=True)

    # --- crooked picture frame: the sofa as it once was, with a heart
    frame = rot_pts(rrect_pts(48, 58, 262, 232, 10), 155, 145, -7)
    cv.shape(frame, (146, 94, 58), INK, 8)
    inner = rot_pts(rrect_pts(72, 82, 238, 208, 6), 155, 145, -7)
    cv.shape(inner, (255, 246, 226), INK, 5)
    mini = rot_pts(rrect_pts(96, 140, 214, 190, 14), 155, 145, -7)
    cv.shape(mini, TEAL, INK, 6)
    for ax in (96, 196):
        arm = rot_pts(rrect_pts(ax, 128, ax + 24, 192, 10), 155, 145, -7)
        cv.shape(arm, TEAL_LIGHT, INK, 5)
    heart(cv, 155, 112, 20, RED)

    # --- sofa shadow, back, back cushions
    cv.fill_ellipse(512, 838, 452, 42, (150, 98, 60))
    cv.shape(rrect_pts(84, 356, 940, 676, 78), TEAL, INK, 9)
    cv.shape(rrect_pts(84, 356, 940, 430, 78), TEAL_LIGHT, None)
    cv.stroke(bezier((118, 432), (380, 404), (650, 404), (908, 432)), 6, TEAL_DARK)
    for x0, x1 in ((128, 392), (632, 896)):
        cv.shape(rrect_pts(x0, 398, x1, 612, 44), TEAL_LIGHT, INK, 7)
        cv.stroke(rrect_pts(x0 + 20, 418, x1 - 20, 592, 34), 5, TEAL)
        for bx in (x0 + 70, x0 + 170):
            for by in (468, 540):
                cv.stamp(bx, by, 9, TEAL_DARK)
                cv.stamp(bx - 3, by - 3, 3.5, TEAL_PALE)
    # centre back cushion, mostly hidden behind the throne of fluff
    cv.shape(rrect_pts(402, 398, 622, 612, 44), TEAL_LIGHT, INK, 7)

    # --- seat base, intact side cushions, arms, legs
    cv.shape(rrect_pts(126, 668, 898, 820, 36), TEAL_DARK, INK, 9)
    for x0, x1 in ((176, 430), (594, 848)):
        cv.shape(rrect_pts(x0, 606, x1, 714, 34), TEAL_PALE, INK, 8)
        cv.stroke(rrect_pts(x0 + 18, 622, x1 - 18, 698, 26), 5, TEAL_LIGHT)
    for x0, x1 in ((36, 186), (838, 988)):
        cv.shape(rrect_pts(x0, 500, x1, 812, 58), TEAL, INK, 9)
        cv.ellipse((x0 + x1) / 2, 518, (x1 - x0) / 2 - 4, 36, TEAL_LIGHT, INK, 7)
        cv.stroke(rrect_pts(x0 + 24, 578, x1 - 24, 782, 34), 5, TEAL_DARK)
    for lx in (150, 844):
        cv.shape([(lx, 812), (lx + 34, 812), (lx + 28, 852), (lx + 6, 852)], INK, INK, 4)

    # --- the exploded centre cushion: wide jagged hole in the seat
    hole_cx, hole_cy = 512, 680
    hole = []
    for i in range(30):
        a = math.radians(i * 360 / 30)
        jag = 1.0 + (0.15 if i % 2 else -0.09)
        hole.append((hole_cx + 252 * jag * math.cos(a),
                     hole_cy + 88 * jag * math.sin(a)))
    cv.shape(hole, HOLE, INK, 8)

    # paw prints pressed across the left cushion, heading for the hole
    paw_print(cv, 238, 650, 30, 78, TEAL)
    paw_print(cv, 322, 684, 30, 96, TEAL)

    # --- fluff eruption behind the dog: one merged throne mound, lobes
    # peeking past both shoulders and spilling over the seat edges
    puff_cluster(cv, [
        (512, 566, 112), (396, 588, 94), (630, 588, 94),
        (318, 580, 74), (708, 596, 76), (448, 638, 102), (580, 638, 102),
        (512, 668, 112), (352, 694, 86), (674, 694, 86),
        (436, 716, 94), (592, 716, 94), (512, 734, 100),
        (302, 682, 50), (722, 682, 50),
        (292, 502, 56), (716, 524, 52),
    ])
    # torn cushion flaps flung outward over the fluff: pale underside
    # with a teal outer stripe and a dashed ripped seam
    for ang, ln in ((178, 104), (2, 104), (146, 92), (34, 92)):
        a = math.radians(ang)
        px, py = hole_cx + 238 * math.cos(a), hole_cy + 80 * math.sin(a)
        tx, ty = -math.sin(a), math.cos(a) * 0.55
        rx, ry = math.cos(a), math.sin(a) * 0.8
        b1 = (px - tx * 46, py - ty * 46)
        b2 = (px + tx * 46, py + ty * 46)
        tip = (px + rx * ln + tx * 26, py + ry * ln + ty * 26)
        notch = (px + rx * ln * 0.55 + tx * 8, py + ry * ln * 0.55 + ty * 8)
        cv.shape([b1, tip, notch, b2], TEAL_PALE, INK, 6)
        cv.stroke([b1, tip], 9, TEAL)
        for k in range(1, 5):
            sx = b1[0] + (b2[0] - b1[0]) * k / 5
            sy = b1[1] + (b2[1] - b1[1]) * k / 5
            cv.stroke([(sx - tx * 7, sy - ty * 7), (sx + tx * 7, sy + ty * 7)],
                      4, CREAM_FUR)
    # cascade down the front of the sofa
    puff_cluster(cv, [(452, 790, 70), (568, 796, 74), (512, 828, 80),
                      (394, 826, 60), (632, 830, 62)])

    # --- tail: a feathery plume wagging behind the left haunch
    plume = smooth_closed([(378, 668), (292, 652), (226, 588), (208, 492),
                           (238, 442), (282, 478), (300, 560), (352, 612)])
    cv.shape(plume, GOLD, INK, 8)
    cv.shape(smooth_closed([(360, 646), (296, 624), (248, 566), (240, 492),
                            (264, 482), (288, 552), (338, 606)]), GOLD_LIGHT, None)
    for k in range(4):
        cv.stroke(bezier((348 - k * 6, 640 - k * 4), (292 - k * 8, 606 - k * 10),
                         (256 - k * 6, 548 - k * 12), (250 - k * 4, 492 - k * 6), 20),
                  5, GOLD_DARK)
    for rx, ry in ((128, 142), (156, 170)):
        cv.arc(332, 504, rx, ry, 186, 224, 7, INK)

    dog_cx = 470
    # right front leg raised: the universal "stop, wasn't me"
    # (drawn before the torso so the shoulder tucks behind the chest)
    raised = bezier((548, 556), (640, 518), (686, 454), (700, 398), 28)
    cv.stroke(raised, 78, INK)
    cv.stroke(raised, 62, GOLD)
    cv.ellipse(704, 356, 47, 58, GOLD_LIGHT, INK, 9, rot=8)
    cv.ellipse(704, 378, 25, 20, PAD, INK, 5, rot=8)          # main pad
    for dx, dy in ((-32, 330), (-11, 316), (12, 316), (33, 330)):
        cv.ellipse(704 + dx, dy, 11, 15, PAD, INK, 4, rot=dx * 0.4)
    for dx in (-21, 0, 22):                                    # toe separations
        cv.stroke([(704 + dx, 336), (704 + dx, 356)], 5, INK)
    puff_cluster(cv, [(658, 458, 28), (632, 476, 20)], shade=False)

    # --- the dog: haunches, torso, cream chest, sitting like royalty
    cv.ellipse(360, 664, 100, 100, GOLD, INK, 9, rot=-14)
    cv.ellipse(584, 664, 100, 100, GOLD, INK, 9, rot=14)
    torso = smooth_closed([(dog_cx - 126, 468), (dog_cx - 146, 596),
                           (dog_cx - 94, 712), (dog_cx + 94, 712),
                           (dog_cx + 146, 596), (dog_cx + 126, 468),
                           (dog_cx, 424)])
    cv.shape(torso, GOLD, INK, 9)
    chest = smooth_closed([(dog_cx - 64, 484), (dog_cx - 78, 606),
                           (dog_cx - 34, 708), (dog_cx + 34, 708),
                           (dog_cx + 78, 606), (dog_cx + 64, 484),
                           (dog_cx, 452)])
    cv.shape(chest, CREAM_FUR, None)
    for i, (fx, fy) in enumerate(((428, 560), (472, 596), (516, 560),
                                  (448, 648), (498, 648))):
        cv.arc(fx, fy, 26, 18, 15, 165, 5, GOLD_LIGHT if i % 2 else GOLD)
    # hind paws planted in the fluff
    for px, rot in ((356, -12), (588, 12)):
        cv.ellipse(px, 750, 68, 40, GOLD_LIGHT, INK, 8, rot=rot)
        for dx in (-26, 0, 26):
            cv.stroke([(px + dx, 726), (px + dx * 1.15, 756)], 6, INK)
    # left front leg, straight down, paw buried in stuffing
    leg = bezier((404, 540), (394, 622), (396, 688), (406, 734), 24)
    cv.stroke(leg, 76, INK)
    cv.stroke(leg, 60, GOLD)
    cv.ellipse(410, 746, 48, 34, GOLD_LIGHT, INK, 8)
    for dx in (-20, 2, 24):
        cv.stroke([(410 + dx, 726), (410 + dx, 754)], 6, INK)

    # --- head: floppy ears first, then the face of innocence
    for sign in (-1, 1):
        ear = smooth_closed([
            (dog_cx + sign * 96, 206), (dog_cx + sign * 168, 248),
            (dog_cx + sign * 182, 392), (dog_cx + sign * 150, 512),
            (dog_cx + sign * 92, 500), (dog_cx + sign * 76, 368),
            (dog_cx + sign * 78, 262)])
        cv.shape(ear, GOLD_DARK, INK, 9)
        inner_ear = smooth_closed([
            (dog_cx + sign * 118, 268), (dog_cx + sign * 152, 330),
            (dog_cx + sign * 146, 448), (dog_cx + sign * 108, 452),
            (dog_cx + sign * 100, 356)])
        cv.shape(inner_ear, GOLD, None)
        for k in range(2):
            cv.stroke(bezier((dog_cx + sign * (126 + k * 16), 308 + k * 10),
                             (dog_cx + sign * (144 + k * 12), 384),
                             (dog_cx + sign * (136 + k * 10), 446),
                             (dog_cx + sign * (122 + k * 8), 482), 20),
                      5, GOLD_DARK)
    head = smooth_closed([(dog_cx - 138, 252), (dog_cx - 152, 360),
                          (dog_cx - 104, 452), (dog_cx, 478),
                          (dog_cx + 104, 452), (dog_cx + 152, 360),
                          (dog_cx + 138, 252), (dog_cx + 70, 182),
                          (dog_cx - 70, 182)])
    cv.shape(head, GOLD, INK, 10)
    # forehead shine + raised-brow wrinkles
    cv.arc(dog_cx, 252, 92, 44, 205, 335, 6, GOLD_LIGHT)
    cv.arc(dog_cx - 66, 262, 44, 20, 190, 340, 5, GOLD_DARK)
    cv.arc(dog_cx + 66, 262, 44, 20, 200, 350, 5, GOLD_DARK)

    # eyes: whites, side-eye pupils glancing at the viewer, heavy lids
    for sign in (-1, 1):
        ex = dog_cx + sign * 66
        cv.ellipse(ex, 312, 37, 29, WHITE, INK, 7)
        cv.stamp(ex + 13, 310, 16, (96, 54, 28))               # iris, shifted right
        cv.stamp(ex + 15, 310, 9, INK)                         # pupil
        cv.stamp(ex + 19, 303, 4.5, WHITE)                     # glint
        cv.arc(ex, 306, 40, 30, 185, 355, 10, INK)             # upper lid
        cv.arc(ex - sign * 4, 330, 34, 22, 25, 140, 5, GOLD_DARK)
    # eyebrows hoisted in pure innocence, inner ends highest
    cv.stroke(bezier((dog_cx - 112, 262), (dog_cx - 84, 238),
                     (dog_cx - 44, 232), (dog_cx - 22, 244), 24), 11, INK)
    cv.stroke(bezier((dog_cx + 22, 244), (dog_cx + 44, 232),
                     (dog_cx + 84, 238), (dog_cx + 112, 262), 24), 11, INK)

    # muzzle, nose, smug asymmetric smirk, tongue tip escaping at the corner
    cv.ellipse(dog_cx, 404, 94, 66, CREAM_FUR, INK, 8)
    cv.ellipse(dog_cx, 368, 38, 27, INK, INK, 6)
    cv.ellipse(dog_cx - 13, 358, 13, 8, (140, 118, 104), None, rot=-18)
    cv.stroke([(dog_cx, 394), (dog_cx, 416)], 7, INK)
    cv.stroke(bezier((dog_cx, 416), (dog_cx - 26, 434), (dog_cx - 52, 434),
                     (dog_cx - 66, 420), 20), 8, INK)
    cv.stroke(bezier((dog_cx, 416), (dog_cx + 34, 440), (dog_cx + 66, 436),
                     (dog_cx + 80, 412), 20), 8, INK)          # the smirk climbs
    tongue = smooth_closed([(dog_cx + 52, 434), (dog_cx + 84, 430),
                            (dog_cx + 88, 462), (dog_cx + 62, 470),
                            (dog_cx + 50, 454)])
    cv.shape(tongue, (240, 130, 140), INK, 6)
    cv.stroke([(dog_cx + 68, 438), (dog_cx + 70, 460)], 4, (206, 96, 108))
    for dx, dy in ((-58, 398), (-70, 416), (58, 398), (70, 416)):
        cv.stamp(dog_cx + dx, dy, 3.5, GOLD_DARK)              # whisker dots
    puff_cluster(cv, [(dog_cx - 140, 486, 26), (dog_cx - 116, 502, 18)], shade=False)  # fluff on the ear

    # scrap of teal cushion fabric worn as a beret, stuffing still attached
    beret = [(dog_cx - 128, 214), (dog_cx - 84, 148), (dog_cx + 6, 128),
              (dog_cx + 62, 168), (dog_cx + 18, 196), (dog_cx - 34, 178),
              (dog_cx - 78, 208), (dog_cx - 108, 238)]
    cv.shape(beret, TEAL, INK, 8)
    cv.stroke(bezier((dog_cx - 104, 196), (dog_cx - 52, 160),
                     (dog_cx + 8, 152), (dog_cx + 44, 174), 24), 5, CREAM_FUR)
    puff_cluster(cv, [(dog_cx + 54, 148, 29), (dog_cx + 82, 166, 19)], shade=False)
    puff_cluster(cv, [(dog_cx - 124, 228, 23), (dog_cx - 102, 246, 15)], shade=False)
    cv.shape([(dog_cx - 124, 212), (dog_cx - 168, 258), (dog_cx - 128, 262),
              (dog_cx - 138, 292), (dog_cx - 104, 246)], TEAL_LIGHT, INK, 6)

    # --- foreground drift across the rug + the evidence trail
    puff_cluster(cv, [(150, 884, 58), (248, 906, 70), (356, 922, 76),
                      (470, 934, 82), (588, 930, 80), (700, 918, 74),
                      (806, 900, 66), (892, 878, 54), (300, 864, 54),
                      (724, 858, 56), (512, 876, 66)])
    # foreground fluff burying the paws and the sofa front
    puff_cluster(cv, [(352, 778, 58), (470, 794, 64), (600, 782, 60),
                      (262, 744, 48), (716, 746, 50), (422, 766, 44)])
    paw_print(cv, 238, 946, 34, -24, FLUFF_DEEP)
    paw_print(cv, 348, 908, 34, -12, FLUFF_DEEP)
    paw_print(cv, 452, 866, 32, 4, FLUFF_DEEP)

    # --- red ball, abandoned mid-crime-scene; floating fluff and feathers
    cv.fill_ellipse(902, 946, 52, 14, (150, 98, 60))
    cv.ellipse(902, 902, 46, 46, RED, INK, 8)
    cv.arc(902, 902, 46, 46, 118, 242, 9, CREAM_FUR)
    cv.ellipse(884, 880, 13, 9, (244, 140, 128), None, rot=-24)
    for cx, cy, r in ((196, 356, 32), (848, 326, 36), (906, 456, 28),
                      (756, 240, 24), (306, 262, 22)):
        puff_cluster(cv, [(cx, cy, r), (cx + r * 0.8, cy + r * 0.35, r * 0.62)],
                     shade=False)
    feather(cv, 336, 138, 88, -22)
    feather(cv, 862, 556, 96, 22)

    # --- speech bubble: the denial itself
    cv.shape([(688, 188), (742, 190), (592, 352)], WHITE, INK, 8)
    cv.shape(rrect_pts(598, 34, 994, 200, 52), WHITE, INK, 10)
    draw_text(cv, "IT CAME", 796, 56, 54)
    draw_text(cv, "LIKE THIS.", 796, 122, 54)

    # --- editorial panel border
    cv.stroke(rrect_pts(16, 16, SIZE - 16, SIZE - 16, 26), 8, INK, closed=True)
    return cv


def main(argv):
    out = argv[1] if len(argv) > 1 else "/output/entry.png"
    parent = os.path.dirname(os.path.abspath(out))
    os.makedirs(parent, exist_ok=True)
    png = draw().downscale_png()
    with open(out, "wb") as fh:
        fh.write(png)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
