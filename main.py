#!/usr/bin/env python3
"""A tiny flour-dusted robot proudly presents a hilariously lopsided sourdough.

Stdlib-only deterministic renderer: shapes are rasterised on a 2x
supersampled canvas, box-downsampled to 1024x1024 and written as a PNG
to /output/entry.png (falling back to ./entry.png when /output is absent).
"""
import math
import os
import struct
import zlib

W = 1024
S = 2                      # supersample factor
N = W * S

INK = (74, 44, 32)         # warm brown outline


def C(hexs):
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


class Canvas:
    def __init__(self):
        self.buf = bytearray(N * N * 3)

    # -- low level -----------------------------------------------------
    def span(self, y, x0, x1, col):
        """Fill one supersampled row segment (coords already scaled)."""
        if y < 0 or y >= N:
            return
        x0 = max(0, x0)
        x1 = min(N - 1, x1)
        if x1 < x0:
            return
        i = (y * N + x0) * 3
        self.buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def blend_span(self, y, x0, x1, col, a):
        if y < 0 or y >= N:
            return
        x0 = max(0, x0)
        x1 = min(N - 1, x1)
        b = self.buf
        ia = 1.0 - a
        for x in range(x0, x1 + 1):
            i = (y * N + x) * 3
            b[i] = int(b[i] * ia + col[0] * a)
            b[i + 1] = int(b[i + 1] * ia + col[1] * a)
            b[i + 2] = int(b[i + 2] * ia + col[2] * a)

    # -- shapes (coordinates in 1024 space) ----------------------------
    def rect(self, x0, y0, x1, y1, col):
        for y in range(int(y0 * S), int(y1 * S)):
            self.span(y, int(x0 * S), int(x1 * S) - 1, col)

    def vgrad(self, x0, y0, x1, y1, top, bot):
        for yy in range(int(y0 * S), int(y1 * S)):
            t = (yy / S - y0) / max(1.0, y1 - y0)
            col = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self.span(yy, int(x0 * S), int(x1 * S) - 1, col)

    def ellipse(self, cx, cy, rx, ry, col, outline=None, ow=5):
        if outline:
            self.ellipse(cx, cy, rx + ow, ry + ow, outline)
        for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            dy = (yy / S - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span(yy, int((cx - dx) * S), int((cx + dx) * S), col)

    def circle(self, cx, cy, r, col, outline=None, ow=5):
        self.ellipse(cx, cy, r, r, col, outline, ow)

    def rrect(self, x0, y0, x1, y1, r, col, outline=None, ow=5):
        if outline:
            self.rrect(x0 - ow, y0 - ow, x1 + ow, y1 + ow, r + ow, outline)
        for yy in range(int(y0 * S), int(y1 * S) + 1):
            y = yy / S
            inset = 0.0
            if y < y0 + r:
                d = (y0 + r - y) / r
                inset = r * (1 - math.sqrt(max(0.0, 1 - d * d)))
            elif y > y1 - r:
                d = (y - (y1 - r)) / r
                inset = r * (1 - math.sqrt(max(0.0, 1 - d * d)))
            self.span(yy, int((x0 + inset) * S), int((x1 - inset) * S), col)

    def poly(self, pts, col, outline=None, ow=5):
        if outline:
            self.thick_line(pts + [pts[0]], ow * 2, outline)
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
            y = yy / S
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(yy, int(nodes[i] * S), int(nodes[i + 1] * S), col)

    def line(self, p1, p2, w, col):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        ln = math.hypot(dx, dy) or 1
        nx, ny = -dy / ln * w / 2, dx / ln * w / 2
        self.poly([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
                   (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)], col)
        self.circle(p1[0], p1[1], w / 2, col)
        self.circle(p2[0], p2[1], w / 2, col)

    def thick_line(self, pts, w, col):
        for i in range(len(pts) - 1):
            self.line(pts[i], pts[i + 1], w, col)

    def arc(self, cx, cy, rx, ry, a0, a1, w, col, n=40):
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / n),
                cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]
        self.thick_line(pts, w, col)

    def blob(self, cx, cy, r, col, seed=0, wob=0.22):
        pts = []
        for i in range(28):
            a = 2 * math.pi * i / 28
            rr = r * (1 + wob * math.sin(3 * a + seed) * 0.6
                      + wob * math.sin(5 * a + seed * 2) * 0.4)
            pts.append((cx + rr * math.cos(a), cy + rr * 0.78 * math.sin(a)))
        self.poly(pts, col)

    def star(self, cx, cy, r, col):
        pts = []
        for i in range(8):
            a = math.pi / 2 + i * math.pi / 4
            rr = r if i % 2 == 0 else r * 0.28
            pts.append((cx + rr * math.cos(a), cy - rr * math.sin(a)))
        self.poly(pts, col)


def cubic(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def curve(*segs):
    pts = []
    for s in segs:
        pts += cubic(*s)[1:] if pts else cubic(*s)
    return pts


FONT = {
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    '-': ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    'D': ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    '!': ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
}


def draw_text(cv, text, cx, cy, px, col):
    w = len(text) * 6 * px - px
    x = cx - w / 2
    for ch in text:
        glyph = FONT[ch]
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == '1':
                    cv.rect(x + c * px, cy - 3.5 * px + r * px,
                            x + (c + 1) * px - 1.5, cy - 3.5 * px + (r + 1) * px - 1.5,
                            col)
        x += 6 * px


def scene(cv):
    # ---- kitchen backdrop -------------------------------------------
    cv.vgrad(0, 0, W, W, C("f9e7c8"), C("f2cd9c"))
    # soft arch of light behind the robot
    cv.rrect(196, 96, 828, 852, 316, C("fff4da"))
    cv.rrect(196, 96, 828, 852, 316, C("fff4da"))
    for i in range(26):  # dotted wallpaper, kept subtle
        for j in range(20):
            if (i + j) % 2 == 0:
                cv.circle(24 + i * 40, 30 + j * 40, 3, C("eed3a8"))

    # window, left
    cv.rrect(58, 118, 252, 392, 26, C("bfe3ea"), INK, 6)
    cv.circle(196, 182, 34, C("ffd66e"))
    cv.blob(118, 196, 30, C("ffffff"), seed=2)
    cv.blob(150, 300, 42, C("a8d5a2"), seed=5)
    cv.blob(216, 330, 36, C("8fc98d"), seed=8)
    cv.rect(148, 118, 162, 392, INK)
    cv.rect(58, 248, 252, 262, INK)
    cv.rrect(44, 392, 266, 416, 10, C("a96a3f"), INK, 5)
    cv.poly([(108, 392), (142, 392), (136, 356), (114, 356)], C("d96f4e"), INK, 4)
    for dx, dy in ((-16, -34), (0, -46), (17, -32)):
        cv.line((125, 360), (125 + dx, 360 + dy), 7, C("5d9c59"))
        cv.ellipse(125 + dx, 356 + dy, 15, 9, C("6fb468"))

    # shelf with jars, right
    cv.rrect(772, 330, 968, 352, 8, C("a96a3f"), INK, 5)
    for x, h, col in ((796, 74, "e8b4b8"), (856, 96, "f6e3b4"), (918, 64, "a9cbb5")):
        cv.rrect(x, 330 - h, x + 44, 330, 10, C(col), INK, 4)
        cv.rrect(x + 4, 322 - h, x + 40, 336 - h, 6, C("8a5636"), INK, 3)
    cv.line((812, 420), (812, 500), 8, INK)          # hanging ladle
    cv.ellipse(812, 522, 24, 30, C("c9ced6"), INK, 4)
    cv.circle(812, 414, 8, C("8a5636"))
    cv.line((906, 420), (906, 486), 8, INK)          # hanging whisk-ish pan
    cv.circle(906, 524, 38, C("5b6672"), INK, 5)
    cv.circle(906, 524, 27, C("79838f"))

    # bunting across the top-left
    string = curve(((8, 30), (150, 96), (300, 96), (430, 22)))
    cv.thick_line(string, 4, C("b98a5e"))
    cols = ["e2705a", "2fa8a0", "f2b64f", "e8b4b8", "7fb069", "e2705a"]
    for i, col in enumerate(cols):
        t = 0.08 + i * 0.15
        x = 8 + 422 * t
        y = 30 + 150 * math.sin(math.pi * t) * 0.55
        cv.poly([(x - 26, y), (x + 26, y - 6), (x, y + 52)], C(col), INK, 3)

    # ---- counter ------------------------------------------------------
    cv.rect(0, 812, W, W, C("b97843"))
    cv.rect(0, 786, W, 824, C("d69a5f"))
    cv.rect(0, 786, W, 796, C("eabd8a"))
    for x in range(0, W, 146):
        cv.rect(x, 824, x + 5, W, C("9c6335"))
    cv.rect(0, 824, W, 830, C("9c6335"))
    # flour spill the robot is slipping on (flat, on the countertop)
    cv.ellipse(512, 856, 248, 40, C("fffaf0"))
    cv.ellipse(330, 866, 96, 26, C("fffaf0"))
    cv.ellipse(706, 868, 104, 27, C("fffaf0"))
    cv.ellipse(452, 884, 60, 16, C("fffaf0"))
    cv.ellipse(620, 886, 66, 16, C("fffaf0"))

    # flour sack, left on the counter
    sack = curve(((96, 812), (86, 730), (96, 668), (128, 646)),
                 ((128, 646), (170, 628), (214, 646), (228, 676)),
                 ((228, 676), (240, 742), (236, 790), (232, 812)))
    cv.poly(sack + [(96, 812)], C("e9dcc3"), INK, 5)
    cv.rrect(116, 632, 216, 668, 14, C("d8c6a4"), INK, 4)
    cv.blob(166, 640, 34, C("ffffff"), seed=4)
    for i in range(5):  # wheat emblem on the sack
        yy = 706 + i * 17
        cv.ellipse(152, yy, 13, 7, C("d9a441"))
        cv.ellipse(182, yy, 13, 7, C("d9a441"))
    cv.line((167, 690), (167, 800), 6, C("b9852f"))

    # rolling pin + eggs, right on the counter
    cv.line((730, 768), (928, 740), 36, INK)
    cv.line((730, 768), (928, 740), 28, C("e3b878"))
    cv.line((696, 774), (744, 766), 16, C("a96a3f"))
    cv.line((914, 742), (962, 734), 16, C("a96a3f"))
    cv.blob(792, 784, 34, C("ffffff"), seed=9)
    for x, y in ((884, 800), (924, 808), (904, 778)):
        cv.ellipse(x, y, 21, 27, C("fff6e8"), INK, 4)

    # ---- robot legs & shoes ------------------------------------------
    cv.ellipse(512, 884, 168, 20, C("e6d7b8"))       # soft shadow
    cv.rrect(442, 764, 486, 848, 18, C("7d8a96"), INK, 5)
    cv.rrect(540, 764, 584, 848, 18, C("7d8a96"), INK, 5)
    cv.rrect(404, 838, 498, 882, 20, C("d94f3d"), INK, 5)     # left shoe
    cv.rrect(404, 862, 498, 882, 10, C("fff6e8"))
    shoe = curve(((540, 848), (612, 838), (668, 852), (676, 872)),
                 ((676, 872), (620, 888), (556, 886), (538, 876)))
    cv.poly(shoe, C("d94f3d"), INK, 5)                        # slipping right shoe
    cv.arc(640, 830, 46, 20, -0.4, 1.1, 6, C("ffffff"))       # slip swoosh

    # ---- body ----------------------------------------------------------
    body = curve(((386, 640), (386, 548), (446, 508), (512, 508)),
                 ((512, 508), (578, 508), (638, 548), (638, 640)),
                 ((638, 640), (638, 736), (584, 790), (512, 790)),
                 ((512, 790), (440, 790), (386, 736), (386, 640)))
    cv.poly(body, C("2fa8a0"), INK, 6)
    cv.ellipse(452, 600, 34, 86, C("57c2b8"))        # enamel shine
    # apron
    apron = curve(((440, 586), (496, 562), (544, 562), (586, 586)),
                  ((586, 586), (606, 676), (598, 758), (560, 782)),
                  ((560, 782), (500, 798), (446, 782), (428, 752)),
                  ((428, 752), (420, 668), (426, 606), (440, 586)))
    cv.poly(apron, C("fffaf0"), INK, 5)
    cv.rrect(478, 692, 548, 756, 12, C("f3e7cf"), INK, 4)   # pocket
    cv.line((448, 586), (430, 540), 10, C("fffaf0"))         # apron straps
    cv.line((578, 586), (596, 540), 10, C("fffaf0"))
    cv.circle(513, 624, 10, C("d94f3d"), INK, 3)             # buttons
    cv.circle(513, 658, 10, C("f2b64f"), INK, 3)
    # flour handprint + smears on the apron
    cv.blob(472, 716, 20, C("ffffff"), seed=6)
    for dx, dy in ((-18, -22), (-6, -27), (7, -27), (18, -20)):
        cv.ellipse(472 + dx, 716 + dy, 6, 11, C("ffffff"))
    cv.blob(560, 640, 17, C("ffffff"), seed=13)
    cv.blob(452, 768, 22, C("ffffff"), seed=15)
    # neckerchief
    cv.poly([(462, 522), (562, 522), (512, 584)], C("e2705a"), INK, 5)
    cv.circle(512, 530, 15, C("c24e38"), INK, 4)

    # ---- arms raised to the board --------------------------------------
    cv.line((420, 596), (330, 452), 44, INK)
    cv.line((420, 596), (330, 452), 34, C("2fa8a0"))
    cv.line((330, 452), (292, 378), 40, INK)
    cv.line((330, 452), (292, 378), 30, C("2fa8a0"))
    cv.line((604, 596), (694, 452), 44, INK)
    cv.line((604, 596), (694, 452), 34, C("2fa8a0"))
    cv.line((694, 452), (736, 356), 40, INK)
    cv.line((694, 452), (736, 356), 30, C("2fa8a0"))
    cv.blob(352, 470, 20, C("ffffff"), seed=17)      # flour on arms
    cv.blob(676, 470, 20, C("ffffff"), seed=19)
    # (oven mitts are drawn later, over the board ends)

    # ---- head ------------------------------------------------------------
    cv.circle(366, 472, 30, C("f2b64f"), INK, 5)     # ear dials
    cv.circle(658, 472, 30, C("f2b64f"), INK, 5)
    cv.circle(366, 472, 13, C("d94f3d"), INK, 3)
    cv.circle(658, 472, 13, C("d94f3d"), INK, 3)
    cv.rrect(376, 356, 648, 566, 92, C("fdf6e9"), INK, 6)
    cv.rrect(410, 392, 614, 534, 64, C("274b52"), INK, 5)   # face screen
    cv.ellipse(462, 428, 52, 20, C("3a646c"))                # screen sheen
    # eyes, gazing up at the loaf
    for ex in (466, 558):
        cv.ellipse(ex, 458, 34, 40, C("ffffff"))
        cv.circle(ex + 5, 436, 17, C("22333a"))
        cv.circle(ex + 11, 428, 6, C("ffffff"))
        cv.arc(ex, 452, 38, 44, math.pi * 1.12, math.pi * 1.88, 7, C("ffd66e"))
    cv.ellipse(436, 500, 24, 14, C("f2a0a0"))        # cheeks
    cv.ellipse(588, 500, 24, 14, C("f2a0a0"))
    mouth = curve(((476, 494), (490, 534), (536, 534), (550, 494)),
                  ((550, 494), (532, 510), (494, 510), (476, 494)))
    cv.poly(mouth, C("7a3428"))
    cv.ellipse(513, 520, 20, 10, C("e2705a"))        # tongue
    # effort sweat drops flying off
    for dx, dy in ((348, 430), (676, 430), (330, 492), (694, 492)):
        drop = curve(((dx, dy - 26), (dx + 15, dy + 2), (dx + 12, dy + 20), (dx, dy + 24)),
                     ((dx, dy + 24), (dx - 12, dy + 20), (dx - 15, dy + 2), (dx, dy - 26)))
        cv.poly(drop, C("8fd0e8"), INK, 3)
    # flour dusting on the head
    cv.blob(430, 380, 30, C("ffffff"), seed=21)
    cv.blob(442, 414, 16, C("ffffff"), seed=47)      # smear on the face screen
    cv.blob(404, 664, 18, C("ffffff"), seed=49)      # dust on the teal body
    cv.blob(622, 700, 16, C("ffffff"), seed=51)
    cv.blob(596, 376, 24, C("ffffff"), seed=23)
    cv.blob(512, 362, 20, C("ffffff"), seed=25)
    cv.blob(398, 520, 18, C("ffffff"), seed=27)
    # (the chef hat has fallen off onto the counter; drawn with the props)

    # ---- the board -------------------------------------------------------
    board = [(222, 348), (806, 300), (814, 344), (230, 394)]
    cv.poly(board, C("c98d54"), INK, 6)
    cv.thick_line([(248, 356), (790, 312)], 5, C("a96a3f"))
    cv.thick_line([(254, 376), (796, 332)], 5, C("a96a3f"))
    cv.circle(262, 366, 9, C("8a5636"))
    cv.blob(330, 344, 26, C("ffffff"), seed=31)      # flour on the board
    cv.blob(600, 322, 22, C("ffffff"), seed=33)

    # ---- THE LOAF: tall on the left, sagging off the right --------------
    loaf = curve(
        ((288, 346), (276, 278), (318, 196), (396, 158)),      # up the tall side
        ((396, 158), (466, 128), (534, 150), (592, 196)),      # proud dome
        ((592, 196), (668, 240), (740, 248), (762, 292)),      # sloping shoulder
        ((762, 292), (788, 344), (778, 414), (724, 442)),      # the droop
        ((724, 442), (676, 460), (644, 414), (650, 354)),      # droop underside
        ((650, 354), (540, 368), (404, 364), (288, 346)),      # base along board
    )
    cv.poly(loaf, C("d98a3d"), INK, 7)
    # golden top light
    top = curve(
        ((314, 322), (304, 252), (346, 196), (412, 170)),
        ((412, 170), (478, 148), (530, 168), (578, 206)),
        ((578, 206), (512, 246), (398, 272), (314, 322)),
    )
    cv.poly(top, C("eda856"))
    # dark baked underside
    under = curve(((298, 346), (404, 364), (540, 368), (648, 354)),
                  ((648, 354), (540, 332), (404, 328), (298, 346)))
    cv.poly(under, C("b96f2a"))
    # droop shading + stretch marks
    cv.ellipse(720, 392, 36, 48, C("c47a30"))
    cv.arc(716, 378, 32, 42, 0.5, 2.4, 5, C("a55f22"))
    cv.arc(724, 402, 25, 33, 0.5, 2.4, 5, C("a55f22"))
    # torn pale crumb face at the tip of the droop, with air holes
    cv.ellipse(716, 428, 40, 27, C("f6ddae"), INK, 4)
    for hx, hy, hr in ((700, 422, 7), (724, 416, 5), (716, 438, 6), (738, 432, 4)):
        cv.circle(hx, hy, hr, C("e3bd7f"))
    # scoring slashes on the tall dome: fat pale cuts, angled
    for x, y, ln, ang in ((382, 228, 116, -0.46), (458, 198, 132, -0.42),
                          (534, 218, 110, -0.34), (602, 260, 82, -0.26)):
        dx, dy = math.cos(ang) * ln / 2, math.sin(ang) * ln / 2
        pts = curve(((x - dx, y - dy), (x - dx * 0.3, y - dy * 0.3 - 13),
                     (x + dx * 0.3, y + dy * 0.3 - 13), (x + dx, y + dy)))
        cv.thick_line(pts, 27, C("f6ddae"))
        cv.thick_line(pts, 9, C("e0b878"))
    # flour dusting + cracks
    cv.blob(428, 166, 30, C("fff3da"), seed=35)
    cv.blob(556, 230, 24, C("fff3da"), seed=37)
    cv.blob(340, 284, 20, C("fff3da"), seed=39)
    cv.thick_line([(352, 312), (382, 300), (400, 312)], 5, C("a55f22"))
    cv.thick_line([(626, 300), (654, 290), (670, 302)], 5, C("a55f22"))
    # oven mitts gripping the board ends, drawn over board and loaf base
    for mx, my, flip in ((276, 374, 1), (756, 336, -1)):
        cv.ellipse(mx, my, 34, 44, C("e2705a"), INK, 5)
        cv.ellipse(mx + flip * 34, my + 14, 16, 22, C("e2705a"), INK, 5)  # thumb
        cv.line((mx - 24, my - 18), (mx + 24, my + 22), 5, C("c24e38"))
        cv.line((mx + 24, my - 18), (mx - 24, my + 22), 5, C("c24e38"))
        cv.rrect(mx - 30, my + 34, mx + 30, my + 52, 8, C("f6e3b4"), INK, 4)

    # steam curls
    for x, y, h in ((420, 104, 64), (540, 92, 78), (660, 150, 56)):
        pts = [(x + 16 * math.sin(i / 9 * math.pi * 1.6), y - h * i / 9)
               for i in range(10)]
        cv.thick_line(pts, 15, C("ffffff"))
        cv.thick_line(pts, 7, C("f3e2c4"))

    # sparkles + falling flour
    for x, y, r in ((252, 168, 26), (806, 196, 30), (770, 96, 20), (300, 84, 18)):
        cv.star(x, y, r, C("f2b64f"))
    for x, y, r in ((282, 452, 7), (744, 470, 8), (700, 540, 6), (322, 556, 6),
                    (262, 620, 8), (766, 624, 7), (512, 300, 6)):
        cv.circle(x, y, r, C("ffffff"))

    # speech bubble
    cv.poly([(796, 178), (724, 262), (852, 206)], C("ffffff"), INK, 5)
    cv.rrect(672, 52, 988, 188, 48, C("ffffff"), INK, 6)
    cv.poly([(782, 184), (734, 254), (842, 198)], C("ffffff"))
    draw_text(cv, "TA-DA!", 830, 120, 8, C("c24e38"))

    # fallen chef hat on the counter, left of the robot
    cv.ellipse(306, 782, 54, 30, C("ffffff"), INK, 5)
    cv.ellipse(348, 770, 36, 24, C("ffffff"), INK, 5)
    cv.poly([(262, 794), (384, 782), (388, 812), (266, 824)], C("f3e7cf"), INK, 4)
    cv.blob(312, 778, 17, C("ffffff"), seed=29)
    # flour poofs at the feet
    cv.blob(400, 868, 30, C("ffffff"), seed=41)
    cv.blob(640, 874, 32, C("ffffff"), seed=43)
    cv.blob(512, 886, 27, C("ffffff"), seed=45)


def downsample(cv):
    out = bytearray(W * W * 3)
    b = cv.buf
    for y in range(W):
        r0 = (2 * y) * N * 3
        r1 = (2 * y + 1) * N * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (b[i0] + b[i0 + 3] + b[i1] + b[i1 + 3] + 2) >> 2
            out[j + 1] = (b[i0 + 1] + b[i0 + 4] + b[i1 + 1] + b[i1 + 4] + 2) >> 2
            out[j + 2] = (b[i0 + 2] + b[i0 + 5] + b[i1 + 2] + b[i1 + 5] + 2) >> 2
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    cv = Canvas()
    scene(cv)
    data = png_bytes(downsample(cv))
    try:
        os.makedirs("/output", exist_ok=True)
        path = "/output/entry.png"
        with open(path, "wb") as f:
            f.write(data)
    except OSError:
        path = os.path.join(os.getcwd(), "entry.png")
        with open(path, "wb") as f:
            f.write(data)
    print(path, len(data))


if __name__ == "__main__":
    main()
