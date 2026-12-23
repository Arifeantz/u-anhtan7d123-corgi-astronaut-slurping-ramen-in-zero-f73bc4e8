#!/usr/bin/env python3
"""Zero-G Slurp: a corgi astronaut wrestling weightless ramen.

Pure-stdlib procedural illustration (no Pillow, no assets, no network).
Rendered on a 2x supersampled raster canvas with span fills, then
box-downsampled to a single 1024x1024 PNG at /output/entry.png.
A path may be given as argv[1] for local checks; the default is the
grader's /output/entry.png.
"""
import math
import os
import random
import struct
import sys
import zlib

S = 2                      # supersample factor
W = H = 1024 * S
random.seed(20261223)      # every star and droplet lands the same way

INK = (43, 32, 58)         # warm dark-plum outline
CREAM = (255, 246, 230)
ORANGE = (232, 138, 62)    # corgi coat
ORANGE_D = (196, 102, 40)
ORANGE_L = (250, 183, 106)
PINK = (250, 150, 155)
SUIT = (244, 247, 252)
SUIT_SH = (198, 211, 230)
TEAL = (24, 168, 175)
RED = (224, 62, 62)
GOLD = (252, 196, 74)
NOODLE = (255, 216, 118)
NOODLE_D = (214, 154, 52)
BROWN = (146, 88, 44)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """Tiny RGB rasterizer: span fills are C-speed slice assignments."""

    def __init__(self):
        self.buf = bytearray(W * H * 3)
        self.clip = None          # (cx, cy, r) circle clip, scaled coords
        self._tables = {}

    # -- low level -----------------------------------------------------
    def span(self, y, x0, x1, color, alpha=255):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if self.clip is not None:
            cx, cy, r = self.clip
            dy = y - cy
            if abs(dy) > r:
                return
            half = math.sqrt(r * r - dy * dy)
            x0 = max(x0, int(cx - half))
            x1 = min(x1, int(cx + half))
        if x1 < x0:
            return
        n = x1 - x0 + 1
        i = (y * W + x0) * 3
        if alpha >= 255:
            self.buf[i:i + n * 3] = bytes(color) * n
        else:
            a = alpha / 255.0
            for ch in range(3):
                key = (color[ch], alpha)
                table = self._tables.get(key)
                if table is None:
                    table = bytes(int(color[ch] * a + v * (1 - a))
                                  for v in range(256))
                    self._tables[key] = table
                seg = bytes(self.buf[i + ch:i + n * 3:3]).translate(table)
                self.buf[i + ch:i + n * 3:3] = seg

    def rect(self, x0, y0, x1, y1, color, alpha=255):
        for y in range(int(y0 * S), int(y1 * S) + 1):
            self.span(y, x0 * S, x1 * S, color, alpha)

    # -- shapes (all coords in 1024-space) -----------------------------
    def ellipse(self, cx, cy, rx, ry, color, alpha=255, outline=None, ow=5):
        if outline is not None:
            self.ellipse(cx, cy, rx + ow, ry + ow, outline, 255)
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            self.span(y, cx - half, cx + half, color, alpha)

    def ring(self, cx, cy, rx, ry, w, color, alpha=255):
        """Ellipse outline only (for the helmet bubble)."""
        cx, cy, rx, ry, w = cx * S, cy * S, rx * S, ry * S, w * S
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            irx, iry = rx - w, ry - w
            ti = (y - cy) / iry
            if abs(ti) <= 1:
                ihalf = irx * math.sqrt(1 - ti * ti)
                self.span(y, cx - half, cx - ihalf, color, alpha)
                self.span(y, cx + ihalf, cx + half, color, alpha)
            else:
                self.span(y, cx - half, cx + half, color, alpha)

    def polygon(self, pts, color, alpha=255, outline=None, ow=5):
        if outline is not None:
            self.polyline(pts + [pts[0]], ow * 2, outline)
        sp = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in sp]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(sp)):
                x0, y0 = sp[i]
                x1, y1 = sp[(i + 1) % len(sp)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], color, alpha)

    def rellipse(self, cx, cy, rx, ry, ang, color, alpha=255,
                 outline=None, ow=5):
        """Rotated ellipse via polygon approximation."""
        a = math.radians(ang)
        pts = []
        for i in range(56):
            t = 2 * math.pi * i / 56
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * math.cos(a) - ey * math.sin(a),
                        cy + ex * math.sin(a) + ey * math.cos(a)))
        self.polygon(pts, color, alpha, outline, ow)

    def line(self, p, q, w, color, alpha=255):
        dist = math.hypot(q[0] - p[0], q[1] - p[1])
        steps = max(2, int(dist / max(2.0, w * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(p[0] + (q[0] - p[0]) * t,
                          p[1] + (q[1] - p[1]) * t,
                          w / 2, w / 2, color, alpha)

    def polyline(self, pts, w, color, alpha=255):
        for i in range(len(pts) - 1):
            self.line(pts[i], pts[i + 1], w, color, alpha)

    def bezier(self, p0, p1, p2, p3, w, color, alpha=255):
        pts = []
        for i in range(41):
            t = i / 40
            u = 1 - t
            pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                        3 * u * t * t * p2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u * u * t * p1[1] +
                        3 * u * t * t * p2[1] + t**3 * p3[1]))
        self.polyline(pts, w, color, alpha)
        return pts

    def arc(self, cx, cy, r, a0, a1, w, color, alpha=255, ry=None):
        pts = []
        n = max(8, int(abs(a1 - a0) / 4))
        for i in range(n + 1):
            t = math.radians(a0 + (a1 - a0) * i / n)
            pts.append((cx + r * math.cos(t),
                        cy + (ry or r) * math.sin(t)))
        self.polyline(pts, w, color, alpha)

    def rrect(self, x0, y0, x1, y1, r, color, alpha=255,
              outline=None, ow=5):
        if outline is not None:
            self.rrect(x0 - ow, y0 - ow, x1 + ow, y1 + ow, r + ow, outline)
        self.rect(x0 + r, y0, x1 - r, y1, color, alpha)
        self.rect(x0, y0 + r, x1, y1 - r, color, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.ellipse(cx, cy, r, r, color, alpha)

    def vgrad(self, x0, y0, x1, y1, top, bottom):
        for y in range(int(y0), int(y1) + 1):
            t = (y - y0) / max(1, y1 - y0)
            for yy in range(y * S, y * S + S):
                self.span(yy, x0 * S, x1 * S, lerp(top, bottom, t))


FONT = {
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
}


def text(c, x, y, s, scale, color):
    cx = x
    for ch in s:
        glyph = FONT[ch]
        for row, line in enumerate(glyph):
            for col, px in enumerate(line):
                if px == "#":
                    c.rect(cx + col * scale, y + row * scale,
                           cx + (col + 1) * scale,
                           y + (row + 1) * scale, color)
        cx += 6 * scale


def sparkle(c, x, y, r, color, alpha=255):
    c.polygon([(x, y - r), (x + r * 0.22, y - r * 0.22), (x + r, y),
               (x + r * 0.22, y + r * 0.22), (x, y + r),
               (x - r * 0.22, y + r * 0.22), (x - r, y),
               (x - r * 0.22, y - r * 0.22)], color, alpha)


def droplet(c, x, y, r, color=GOLD):
    c.ellipse(x, y, r, r * 1.15, color, outline=INK, ow=2.5)
    c.ellipse(x - r * 0.35, y - r * 0.4, r * 0.32, r * 0.32, CREAM)


# ---------------------------------------------------------------- scene
def draw(c):
    # station wall: deep teal-navy, warm lamp glow top-left
    c.vgrad(0, 0, 1023, 1023, (44, 58, 102), (20, 24, 52))
    for i in range(40, 0, -1):                # smooth warm lamp glow
        r = i * 15
        c.ellipse(-60, -50, r, r * 0.8, (255, 186, 110), 4)
    # wall panels + rivets + a handrail the corgi is ignoring
    for x in (128, 896):
        c.line((x, 0), (x, 1024), 4, (90, 110, 160), 120)
    c.line((0, 905), (1024, 905), 4, (90, 110, 160), 110)
    for x in range(48, 1024, 96):
        c.ellipse(x, 882, 5, 5, (150, 170, 205), 160)
    c.line((36, 958), (988, 958), 16, (120, 140, 180))
    c.line((36, 952), (988, 952), 6, (190, 208, 235))
    for x in (120, 512, 904):
        c.line((x, 958), (x, 1006), 12, (100, 120, 160))
    # little wall lights
    for x, col in ((70, RED), (112, TEAL), (154, GOLD)):
        c.ellipse(x, 820, 11, 11, col, outline=INK, ow=3)
        c.ellipse(x - 3, 816, 4, 4, CREAM)

    # ---- the big round window, Earth filling it ----------------------
    wx, wy, wr = 722, 352, 306
    c.ellipse(wx + 10, wy + 16, wr + 14, wr + 14, (10, 12, 34), 130)
    c.ellipse(wx, wy, wr + 16, wr + 16, (126, 148, 182), outline=INK, ow=6)
    c.ellipse(wx, wy, wr, wr, (70, 92, 128))
    c.clip = (wx * S, wy * S, (wr - 14) * S)
    c.vgrad(wx - wr, wy - wr, wx + wr, wy + wr, (6, 12, 44), (18, 52, 104))
    for _ in range(150):                       # stars
        x = random.uniform(wx - wr, wx + wr)
        y = random.uniform(wy - wr, wy + wr)
        r = random.uniform(1.2, 3.4)
        c.ellipse(x, y, r, r, CREAM, random.randint(120, 255))
    sparkle(c, 548, 150, 17, CREAM, 230)
    sparkle(c, 930, 128, 13, (190, 225, 255), 220)
    # Earth, low in the window so the corgi floats beside it
    ex, ey, er = 806, 512, 232
    c.ellipse(ex, ey, er + 13, er + 13, (96, 205, 255), 90)   # atmosphere
    c.ellipse(ex, ey, er, er, (34, 112, 205))
    c.ellipse(ex - 52, ey - 58, er * 0.82, er * 0.82, (52, 140, 228))
    c.ellipse(ex + 96, ey + 92, er * 0.72, er * 0.72, (24, 84, 170), 150)
    land = (74, 186, 112)
    land_d = (46, 148, 92)
    # irregular continent blobs, clustered like real landmasses
    for (x, y, rx, ry, ang, col) in (
            (700, 396, 74, 44, -24, land), (748, 428, 52, 62, 18, land_d),
            (668, 440, 40, 30, 10, land_d), (790, 392, 36, 26, -12, land),
            (896, 352, 66, 38, 12, land), (940, 402, 40, 30, 30, land_d),
            (922, 486, 50, 76, -14, land_d), (884, 548, 38, 30, 8, land),
            (700, 570, 60, 36, 26, land), (752, 596, 44, 28, -6, land_d),
            (846, 618, 76, 38, -8, land_d), (640, 512, 34, 44, 20, land)):
        c.rellipse(x, y, rx, ry, ang, col)
    c.ellipse(ex - 40, ey - er + 16, 62, 17, CREAM, 200)      # polar cap
    # thin swirling cloud bands, translucent so the ocean shows through
    for (x, y, rx, ry, a) in ((690, 372, 92, 15, 105), (858, 430, 112, 18, 95),
                              (742, 540, 104, 17, 100), (906, 586, 80, 14, 90),
                              (806, 322, 70, 12, 85), (652, 478, 58, 11, 85),
                              (790, 468, 66, 11, 80), (716, 628, 72, 12, 85)):
        c.rellipse(x, y, rx, ry, -8, CREAM, a)
    c.arc(760, 452, 58, 150, 330, 10, CREAM, 130, ry=26)      # cloud swirl
    c.arc(892, 520, 46, 170, 350, 9, CREAM, 115, ry=21)
    c.arc(ex, ey, er - 4, 118, 232, 13, (170, 232, 255), 200)  # sunlit rim
    c.clip = None
    c.ring(wx, wy, wr - 6, wr - 6, 12, (176, 196, 224))
    c.arc(wx, wy, wr + 8, 150, 235, 10, (215, 230, 250), 200)
    for i in range(12):                       # frame bolts
        t = 2 * math.pi * i / 12 + 0.26
        bx, by = wx + (wr + 4) * math.cos(t), wy + (wr + 4) * math.sin(t)
        c.ellipse(bx, by, 10, 10, (88, 108, 146), outline=INK, ow=2.5)
        c.ellipse(bx - 3, by - 3, 3.5, 3.5, (210, 226, 248))

    # soft shadow the floating corgi casts on the wall
    c.rellipse(330, 560, 250, 300, -12, (8, 10, 32), 90)

    # ---- corgi: tail, legs, suit, arms -------------------------------
    # life-support backpack peeking out behind the suit
    c.rrect(118, 592, 216, 778, 30, (168, 192, 222), outline=INK, ow=6)
    c.rrect(138, 618, 168, 724, 14, TEAL, outline=INK, ow=4)
    c.rrect(178, 618, 208, 724, 14, (240, 244, 250), outline=INK, ow=4)
    c.ellipse(153, 640, 8, 8, CREAM)
    c.ellipse(193, 640, 8, 8, RED)
    # stubby corgi tail wagging out of the suit's back hatch
    c.polygon([(196, 756), (118, 806), (206, 818)], ORANGE,
              outline=INK, ow=6)
    c.ellipse(140, 800, 24, 17, CREAM)
    # stubby suit legs kicking in zero-g, orange boot soles
    c.line((300, 770), (238, 862), 74, INK)
    c.line((300, 770), (238, 862), 60, SUIT)
    c.line((452, 782), (520, 856), 74, INK)
    c.line((452, 782), (520, 856), 60, SUIT)
    c.rellipse(224, 878, 52, 34, -24, ORANGE, outline=INK, ow=6)
    c.rellipse(540, 872, 52, 34, 20, ORANGE, outline=INK, ow=6)
    c.rellipse(214, 888, 40, 18, -24, ORANGE_D)
    c.rellipse(552, 882, 40, 18, 20, ORANGE_D)
    # torso: a round little spacesuit, tilted as it drifts
    c.rellipse(368, 668, 188, 172, -9, SUIT, outline=INK, ow=7)
    c.rellipse(430, 742, 150, 110, -9, SUIT_SH, 130)
    c.rellipse(318, 592, 120, 82, -9, CREAM, 150)
    c.arc(368, 668, 176, 18, 96, 20, TEAL, ry=160)            # suit stripes
    c.arc(368, 668, 176, 104, 140, 20, RED, ry=160)
    # chest control pack
    c.rrect(292, 634, 468, 746, 26, (222, 232, 246), outline=INK, ow=6)
    c.rrect(314, 652, 408, 698, 10, (26, 60, 86))
    c.polyline([(322, 676), (342, 676), (352, 660), (364, 688),
                (374, 676), (400, 676)], 5, (96, 255, 190))
    for (x, col) in ((318, RED), (356, GOLD), (394, TEAL)):
        c.ellipse(x + 14, 722, 13, 13, col, outline=INK, ow=3)
        c.ellipse(x + 9, 717, 4, 4, CREAM)
    c.ellipse(438, 676, 22, 22, GOLD, outline=INK, ow=3)      # paw patch
    c.ellipse(438, 684, 9, 7, BROWN)
    for dx, dy in ((-12, -8), (0, -13), (12, -8)):
        c.ellipse(438 + dx, 676 + dy, 5, 6, BROWN)
    # left arm waving for balance, orange paw out of the cuff
    c.line((232, 632), (150, 540), 66, INK)
    c.line((232, 632), (150, 540), 52, SUIT)
    c.line((168, 562), (142, 532), 56, TEAL)
    c.ellipse(128, 516, 38, 34, ORANGE, outline=INK, ow=6)
    for dx in (-20, 0, 20):
        c.line((128 + dx, 492), (128 + dx, 508), 5, ORANGE_D)
    # right arm reaching up to the chopsticks
    c.line((508, 636), (596, 528), 66, INK)
    c.line((508, 636), (596, 528), 52, SUIT)
    c.line((572, 556), (598, 524), 56, RED)

    # ---- head inside its bubble --------------------------------------
    c.polygon([(222, 330), (196, 168), (312, 238)], ORANGE,
              outline=INK, ow=7)                              # ears
    c.polygon([(452, 300), (512, 152), (556, 306)], ORANGE,
              outline=INK, ow=7)
    c.polygon([(232, 300), (220, 206), (286, 252)], PINK)
    c.polygon([(470, 282), (504, 190), (528, 284)], PINK)
    c.ellipse(356, 388, 178, 158, ORANGE, outline=INK, ow=7)
    c.ellipse(300, 322, 120, 84, ORANGE_L, 130)
    c.rellipse(356, 330, 52, 96, 6, CREAM)                    # white blaze
    c.ellipse(252, 462, 74, 62, CREAM)                        # cheeks
    c.ellipse(452, 458, 78, 64, CREAM)
    c.ellipse(404, 472, 104, 74, CREAM)                       # muzzle
    c.ellipse(238, 428, 30, 19, PINK, 165)                    # blush
    c.ellipse(512, 420, 28, 18, PINK, 165)
    # eyes locked sideways on the escaping noodles
    for exx in (296, 434):
        c.ellipse(exx, 366, 30, 38, CREAM, outline=INK, ow=4)
        c.ellipse(exx + 14, 360, 18, 26, (34, 24, 34))
        c.ellipse(exx + 20, 348, 7, 9, CREAM)
        c.ellipse(exx + 7, 374, 4, 5, CREAM)
    c.arc(296, 322, 34, 196, 322, 9, ORANGE_D)                # raised brows
    c.arc(434, 312, 34, 200, 326, 9, ORANGE_D)
    c.rellipse(452, 438, 34, 25, -8, (52, 36, 48), outline=INK, ow=4)
    c.ellipse(440, 429, 11, 7, (150, 130, 150))               # nose shine
    # open slurp mouth, tongue out to meet the strand
    c.rellipse(486, 500, 34, 28, 18, (122, 44, 54), outline=INK, ow=5)
    c.rellipse(494, 514, 22, 13, 18, PINK)
    c.arc(430, 486, 44, 18, 92, 7, INK)                       # grin line
    for dx, dy in ((-58, 6), (-44, 20), (66, -2)):
        c.ellipse(452 + dx, 452 + dy, 3.5, 3.5, ORANGE_D)    # freckles

    # helmet bubble + collar + the all-important noodle port
    c.ellipse(362, 376, 228, 218, (150, 220, 255), 34)
    c.ring(362, 376, 228, 218, 11, (225, 244, 255), 235)
    c.arc(362, 376, 205, 138, 218, 15, CREAM, 190)
    c.arc(362, 376, 188, 152, 196, 8, CREAM, 150)
    c.rellipse(362, 600, 136, 27, -4, (96, 122, 160), outline=INK, ow=6)
    c.rellipse(362, 592, 126, 20, -4, (168, 192, 222))
    for bx in (268, 322, 402, 456):           # collar bolts
        c.ellipse(bx, 600, 6, 6, (70, 92, 128), outline=INK, ow=2)
    c.ellipse(556, 448, 29, 29, TEAL, outline=INK, ow=6)      # noodle port
    c.ellipse(556, 448, 16, 16, (16, 70, 84))
    c.ellipse(556, 448, 8, 8, NOODLE)

    # ---- ramen cup, drifting in front of Earth -----------------------
    # tether from suit belt to cup so lunch cannot escape to orbit
    pts = []
    for i in range(31):
        t = i / 30
        pts.append((512 + 150 * t, 736 + 46 * math.sin(t * math.pi) + 8 * t))
    for i in range(0, 30, 3):
        c.line(pts[i], pts[i + 1], 6, (190, 208, 235))
    cupx, cupy = 748, 690
    c.polygon([(cupx - 122, cupy - 88), (cupx + 122, cupy - 88),
               (cupx + 88, cupy + 104), (cupx - 88, cupy + 104)],
              RED, outline=INK, ow=7)
    c.polygon([(cupx - 112, cupy - 30), (cupx + 112, cupy - 30),
               (cupx + 104, cupy + 26), (cupx - 104, cupy + 26)], CREAM)
    c.polygon([(cupx - 100, cupy + 44), (cupx + 100, cupy + 44),
               (cupx + 92, cupy + 78), (cupx - 92, cupy + 78)], GOLD)
    text(c, cupx - 66, cupy - 22, "RAMEN", 5, RED)
    c.ellipse(cupx, cupy - 88, 126, 36, (255, 238, 205), outline=INK, ow=6)
    c.ellipse(cupx, cupy - 88, 112, 29, (238, 166, 66))      # broth
    for (x, y, rx) in ((700, 592, 44), (752, 584, 52), (800, 594, 40)):
        c.arc(x, y, rx, 180, 360, 11, NOODLE, ry=rx * 0.42)   # noodle mound
        c.arc(x, y + 8, rx * 0.7, 180, 360, 9, NOODLE_D, ry=rx * 0.3)
    for x, y in ((684, 600), (726, 612), (788, 606), (820, 596), (748, 618)):
        c.ellipse(x, y, 7, 5, (72, 180, 96))                 # spring onion
    c.ellipse(690, 606, 21, 15, CREAM, outline=INK, ow=3)     # egg in cup
    c.ellipse(690, 606, 9, 7, GOLD)
    # peeled lid floating off on its own little adventure
    c.rellipse(884, 548, 58, 20, -28, (240, 244, 250), outline=INK, ow=5)
    c.rellipse(884, 544, 44, 13, -28, RED)
    c.bezier((852, 560), (828, 588), (838, 610), (822, 632), 4,
             (190, 208, 235))
    # steam puffs that drift sideways instead of rising
    for (x, y, rx, ry, a) in ((688, 548, 34, 17, 70), (716, 522, 26, 14, 60),
                              (806, 540, 30, 15, 65), (838, 516, 21, 12, 55),
                              (756, 506, 24, 12, 50)):
        c.rellipse(x, y, rx, ry, -14, CREAM, a)

    # ---- the noodle battle -------------------------------------------
    # strands from cup up to the chopstick tips, waving weightlessly
    strands = [
        ((716, 596), (660, 520), (700, 452), (662, 404)),
        ((744, 590), (700, 512), (724, 448), (680, 398)),
        ((772, 596), (742, 522), (748, 458), (696, 406)),
        ((700, 602), (626, 540), (648, 470), (650, 414)),
    ]
    for s in strands:
        c.bezier(*s, 15, NOODLE_D)
    for s in strands:
        c.bezier(*s, 9, NOODLE)
    # one strand escaping sideways in a loop, droplets in tow
    c.bezier((680, 404), (612, 330), (700, 262), (618, 216), 13, NOODLE_D)
    c.bezier((680, 404), (612, 330), (700, 262), (618, 216), 8, NOODLE)
    c.arc(606, 202, 30, -90, 250, 12, NOODLE_D)
    c.arc(606, 202, 30, -90, 250, 7, NOODLE)
    # the prize strand: tips -> noodle port -> mouth, sagging in a U
    c.bezier((664, 408), (622, 430), (596, 438), (562, 446), 14, NOODLE_D)
    c.bezier((664, 408), (622, 430), (596, 438), (562, 446), 8, NOODLE)
    c.bezier((550, 456), (524, 512), (514, 514), (492, 502), 13, NOODLE_D)
    c.bezier((550, 456), (524, 512), (514, 514), (492, 502), 8, NOODLE)
    c.bezier((492, 502), (478, 528), (500, 544), (486, 562), 10, NOODLE_D)
    c.bezier((492, 502), (478, 528), (500, 544), (486, 562), 6, NOODLE)

    # chopsticks pinching the bundle, paw wrapped round them
    c.line((572, 528), (702, 386), 17, INK)
    c.line((572, 528), (702, 386), 11, BROWN)
    c.line((600, 542), (718, 412), 17, INK)
    c.line((600, 542), (718, 412), 11, (176, 112, 58))
    c.ellipse(618, 486, 42, 38, ORANGE, outline=INK, ow=6)    # paw
    for dx in (-22, -4, 14):
        c.line((618 + dx, 456), (622 + dx, 476), 5, ORANGE_D)
    c.ellipse(600, 512, 17, 14, CREAM)                        # paw pad hint

    # escapees: shrimp, narutomaki, egg, broth droplets, sparkles
    # a whole shrimp: one solid curled body, striped, drifting clear
    c.arc(116, 198, 50, 118, 392, 46, INK)
    c.arc(116, 198, 50, 118, 392, 36, (255, 138, 110))
    c.arc(116, 198, 50, 150, 360, 16, (255, 176, 148))
    for ang in (170, 215, 260, 305, 345):                     # segment stripes
        t = math.radians(ang)
        c.line((116 + 34 * math.cos(t), 198 + 34 * math.sin(t)),
               (116 + 66 * math.cos(t), 198 + 66 * math.sin(t)),
               7, (255, 224, 205))
    c.polygon([(78, 158), (36, 124), (92, 120)], (255, 110, 90),
              outline=INK, ow=4)                             # tail fan
    c.polygon([(84, 166), (44, 158), (92, 138)], (255, 150, 120),
              outline=INK, ow=4)
    c.ellipse(160, 226, 8, 8, INK)                            # shrimp eye
    c.ellipse(163, 223, 3, 3, CREAM)
    c.bezier((166, 216), (198, 196), (218, 204), (242, 186), 4, INK)
    c.ellipse(588, 128, 34, 34, CREAM, outline=INK, ow=5)     # narutomaki
    c.arc(588, 128, 21, 0, 300, 9, PINK)
    c.arc(588, 128, 10, 120, 470, 8, (240, 96, 130))
    c.rellipse(918, 824, 40, 30, 24, CREAM, outline=INK, ow=5)  # egg
    c.ellipse(918, 824, 17, 14, GOLD, outline=INK, ow=3)
    for (x, y, r) in ((640, 300, 11), (712, 336, 8), (596, 392, 9),
                      (762, 452, 10), (560, 560, 8), (852, 640, 9),
                      (500, 180, 8), (668, 150, 7)):
        droplet(c, x, y, r)
    sparkle(c, 196, 120, 20, GOLD, 235)
    sparkle(c, 908, 908, 16, GOLD, 220)
    sparkle(c, 96, 700, 14, CREAM, 200)
    # motion arcs: cup wobbling, paw scrabbling
    c.arc(cupx, cupy, 158, 128, 196, 8, CREAM, 150)
    c.arc(cupx, cupy, 158, -24, 38, 8, CREAM, 130)
    c.arc(618, 486, 66, 150, 226, 8, CREAM, 150)

    # gentle vignette to seat the scene
    for i in range(46):
        a = int(70 * (1 - i / 46))
        for yy in range(i * S, i * S + S):
            c.span(yy, 0, W - 1, (6, 8, 26), a)
            c.span(H - 1 - yy, 0, W - 1, (6, 8, 26), a)


def write_png(c, path):
    """Box-downsample 2x and encode a PNG with only zlib/struct."""
    rows = []
    buf = c.buf
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = r0 + W * 3
        row = bytearray(1024 * 3)
        for x in range(1024):
            i = r0 + x * 6
            j = r1 + x * 6
            o = x * 3
            row[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) >> 2
            row[o + 1] = (buf[i + 1] + buf[i + 4] +
                          buf[j + 1] + buf[j + 4]) >> 2
            row[o + 2] = (buf[i + 2] + buf[i + 5] +
                          buf[j + 2] + buf[j + 5]) >> 2
        rows.append(b"\x00" + bytes(row))
    raw = b"".join(rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    canvas = Canvas()
    draw(canvas)
    size = write_png(canvas, path)
    print(f"wrote {path}: 1024x1024, {size} bytes")


if __name__ == "__main__":
    main()
