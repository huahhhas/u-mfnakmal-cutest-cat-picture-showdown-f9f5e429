"""Cutest Cat Picture Showdown -- entry program.

Draws one AI-generated picture of a cat, entirely procedurally with the
Python standard library (no network, no external assets, no model calls):
a tiny ginger kitten with big round eyes peeking out of a cardboard box,
a ball of yarn at its side, warm morning light.

Writes the picture to /output/entry.png (1024x1024 PNG, well under 1 MiB).
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024

# --- palette ---------------------------------------------------------------
CREAM_TOP = (255, 233, 201)
CREAM_BOT = (255, 212, 164)
FUR = (242, 166, 90)
FUR_LIGHT = (250, 196, 128)
FUR_DARK = (210, 128, 52)
WHITE = (255, 250, 244)
PINK = (244, 150, 170)
PINK_DARK = (232, 110, 130)
BOX = (198, 139, 78)
BOX_DARK = (170, 110, 56)
BOX_LIGHT = (214, 160, 100)
TAPE = (233, 201, 140)
IRIS = (226, 138, 38)
IRIS_DARK = (176, 100, 20)
BLACK = (30, 22, 18)
YARN = (222, 92, 112)
SHADOW = (120, 70, 40)

canvas = bytearray(W * H * 3)


def _idx(x, y):
    return (y * W + x) * 3


def put(x, y, color):
    if 0 <= x < W and 0 <= y < H:
        i = _idx(x, y)
        canvas[i] = color[0]
        canvas[i + 1] = color[1]
        canvas[i + 2] = color[2]


def blend(c1, c2, t):
    """Linear blend of two RGB colors, t=0 -> c1, t=1 -> c2."""
    return (round(c1[0] + (c2[0] - c1[0]) * t),
            round(c1[1] + (c2[1] - c1[1]) * t),
            round(c1[2] + (c2[2] - c1[2]) * t))


def hspan(y, x0, x1, color):
    """Fill a horizontal run of pixels on row y (clipped)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    n = x1 - x0 + 1
    i = _idx(x0, y)
    canvas[i:i + n * 3] = bytes(color) * n


def disc(cx, cy, r, color):
    """Filled circle, scanline based."""
    r2 = r * r
    for y in range(cy - r, cy + r + 1):
        dy = y - cy
        dx = int(math.sqrt(max(0, r2 - dy * dy)))
        hspan(y, cx - dx, cx + dx, color)


def ellipse(cx, cy, rx, ry, color):
    """Filled axis-aligned ellipse, scanline based."""
    for y in range(cy - ry, cy + ry + 1):
        dy = (y - cy) / ry
        rem = 1.0 - dy * dy
        if rem < 0:
            continue
        dx = int(rx * math.sqrt(rem))
        hspan(y, cx - dx, cx + dx, color)


def soft_disc(cx, cy, r, color, alpha):
    """Filled circle blended over the background (for bokeh / shadows)."""
    r2 = r * r
    for y in range(cy - r, cy + r + 1):
        dy = y - cy
        dx = int(math.sqrt(max(0, r2 - dy * dy)))
        for x in range(cx - dx, cx + dx + 1):
            if 0 <= x < W and 0 <= y < H:
                i = _idx(x, y)
                bg = (canvas[i], canvas[i + 1], canvas[i + 2])
                c = blend(bg, color, alpha)
                canvas[i] = c[0]
                canvas[i + 1] = c[1]
                canvas[i + 2] = c[2]


def rect(x0, y0, x1, y1, color):
    for y in range(max(0, y0), min(H, y1 + 1)):
        hspan(y, x0, x1, color)


def rrect(x0, y0, x1, y1, r, color):
    """Filled rounded rectangle."""
    rect(x0 + r, y0, x1 - r, y1, color)
    rect(x0, y0 + r, x1, y1 - r, color)
    disc(x0 + r, y0 + r, r, color)
    disc(x1 - r, y0 + r, r, color)
    disc(x0 + r, y1 - r, r, color)
    disc(x1 - r, y1 - r, r, color)


def tri(p1, p2, p3, color):
    """Filled triangle via scanlines."""
    pts = sorted([p1, p2, p3], key=lambda p: p[1])
    (x1, y1), (x2, y2), (x3, y3) = pts
    for y in range(y1, y3 + 1):
        if y <= y2:
            if y2 == y1:
                xa = x2
            else:
                xa = x1 + (x2 - x1) * (y - y1) / (y2 - y1)
        else:
            xa = x2 + (x3 - x2) * (y - y2) / (y3 - y2) if y3 != y2 else x3
        if y3 == y1:
            xb = x1
        else:
            xb = x1 + (x3 - x1) * (y - y1) / (y3 - y1)
        hspan(y, int(min(xa, xb)), int(max(xa, xb)), color)


def thick_line(x0, y0, x1, y1, w, color):
    """Line drawn as a chain of small discs."""
    steps = int(math.hypot(x1 - x0, y1 - y0)) + 1
    for s in range(steps + 1):
        t = s / max(1, steps)
        x = int(x0 + (x1 - x0) * t)
        y = int(y0 + (y1 - y0) * t)
        disc(x, y, w, color)


def arc(cx, cy, r, a0, a1, w, color):
    """Arc (angles in radians) drawn as small discs."""
    steps = max(8, int(abs(a1 - a0) * r))
    for s in range(steps + 1):
        a = a0 + (a1 - a0) * s / steps
        disc(int(cx + r * math.cos(a)), int(cy + r * math.sin(a)), w, color)


# --- scene -----------------------------------------------------------------

def draw_background():
    for y in range(H):
        t = y / (H - 1)
        c = blend(CREAM_TOP, CREAM_BOT, t)
        hspan(y, 0, W - 1, c)
    # soft warm bokeh spots, high in the frame
    for (bx, by, br, a) in [(150, 150, 90, 0.25), (880, 120, 110, 0.22),
                            (820, 300, 60, 0.20), (120, 330, 55, 0.18),
                            (930, 480, 70, 0.15), (60, 560, 65, 0.15)]:
        soft_disc(bx, by, br, (255, 255, 255), a)
    # gentle floor shadow under the box
    soft_disc(512, 950, 330, SHADOW, 0.10)


def draw_heart(cx, cy, s, color):
    disc(cx - s // 2, cy - s // 4, s // 2, color)
    disc(cx + s // 2, cy - s // 4, s // 2, color)
    tri((cx - s, cy - s // 6), (cx + s, cy - s // 6), (cx, cy + s), color)


def draw_box():
    # back rim (inside of the box, behind the kitten)
    rect(196, 636, 828, 668, BOX_DARK)
    # front face
    rect(196, 668, 828, 958, BOX)
    # side shading + top edge highlight
    rect(196, 668, 828, 678, BOX_LIGHT)
    rect(196, 668, 210, 958, BOX_DARK)
    # packing tape strip down the middle
    rect(492, 668, 532, 958, TAPE)
    rect(492, 668, 498, 958, (210, 175, 110))
    # open flaps sticking out at the sides
    tri((196, 640), (120, 600), (196, 700), BOX_LIGHT)
    tri((828, 640), (904, 600), (828, 700), BOX_LIGHT)
    # little heart stamped on the box front, right of the tape
    draw_heart(700, 850, 34, PINK_DARK)


def draw_tail():
    # curling tail rising on the right, smooth with a pale tip
    pts = [(700, 780), (770, 720), (810, 640), (815, 560),
           (790, 490), (745, 455)]
    for i in range(len(pts) - 1):
        thick_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], 26, FUR)
    disc(745, 455, 26, FUR_LIGHT)


def draw_body():
    ellipse(512, 730, 195, 150, FUR)
    # white chest patch
    ellipse(512, 760, 115, 105, WHITE)
    # faint tabby stripes on the body
    for (sx, sy) in [(360, 690), (664, 690), (345, 760), (679, 760)]:
        ellipse(sx, sy, 26, 10, FUR_DARK)
    # paws draped over the box rim
    ellipse(408, 668, 62, 42, FUR_LIGHT)
    ellipse(616, 668, 62, 42, FUR_LIGHT)
    for px in (392, 410, 428):
        disc(px, 690, 9, PINK)
    for px in (596, 614, 632):
        disc(px, 690, 9, PINK)


def draw_ear(cx, tip_x, tip_y, inner):
    # outer ear triangle + pink inner ear
    tri((cx - 78, 330), (cx + 78, 330), (tip_x, tip_y), FUR)
    tri((cx - 48, 322), (cx + 48, 322), (tip_x, tip_y + 42), PINK if inner else FUR_LIGHT)


def draw_eye(cx, cy):
    # big round cute eye: white, amber iris, black pupil, two highlights
    ellipse(cx, cy, 48, 58, WHITE)
    disc(cx, cy, 37, IRIS_DARK)
    disc(cx, cy, 33, IRIS)
    disc(cx, cy + 2, 19, BLACK)
    disc(cx - 12, cy - 14, 11, WHITE)
    disc(cx + 12, cy + 14, 5, WHITE)


def draw_head():
    # ears first so the head circle overlaps their bases
    draw_ear(372, 330, 218, True)
    draw_ear(652, 694, 218, True)
    # head
    disc(512, 480, 212, FUR)
    # lighter cheek fur around the muzzle
    ellipse(512, 545, 150, 105, FUR_LIGHT)
    # forehead tabby stripes
    for (sx, ang) in [(452, -0.35), (512, 0.0), (572, 0.35)]:
        x0 = int(sx - 14 * math.cos(ang))
        y0 = int(300 - 14 * math.sin(ang))
        x1 = int(sx + 14 * math.cos(ang))
        y1 = int(300 + 14 * math.sin(ang))
        thick_line(x0, y0 - 18, x1, y1 - 18, 9, FUR_DARK)
    # cheek stripes
    thick_line(318, 470, 352, 478, 7, FUR_DARK)
    thick_line(318, 505, 352, 500, 7, FUR_DARK)
    thick_line(706, 470, 672, 478, 7, FUR_DARK)
    thick_line(706, 505, 672, 500, 7, FUR_DARK)
    # muzzle: two white puffs
    ellipse(468, 575, 52, 40, WHITE)
    ellipse(556, 575, 52, 40, WHITE)
    # eyes
    draw_eye(428, 468)
    draw_eye(596, 468)
    # pink triangle nose
    tri((494, 548), (530, 548), (512, 570), PINK_DARK)
    # little mouth: two small arcs under the nose
    arc(497, 572, 15, 0.15, 1.45, 4, (120, 70, 60))
    arc(527, 572, 15, 1.69, 2.99, 4, (120, 70, 60))
    # whiskers, fanning out from the muzzle sides
    for (wy, dx) in [(540, -1), (560, -1), (580, -1)]:
        thick_line(412, wy, 412 + 118 * dx, wy - 22, 3, (255, 255, 255))
    for (wy, dx) in [(540, 1), (560, 1), (580, 1)]:
        thick_line(612, wy, 612 + 118 * dx, wy - 22, 3, (255, 255, 255))


def draw_yarn():
    # ball of yarn on the floor, left of the box, with a loose strand
    soft_disc(168, 918, 78, SHADOW, 0.12)
    disc(168, 900, 58, YARN)
    arc(168, 900, 40, 0.3, 2.4, 4, (180, 60, 85))
    arc(168, 900, 24, 2.6, 5.2, 4, (180, 60, 85))
    arc(168, 900, 52, 3.6, 5.6, 4, (240, 130, 150))
    thick_line(220, 920, 300, 950, 4, YARN)
    thick_line(300, 950, 340, 930, 4, YARN)


def draw_floating_hearts():
    draw_heart(150, 480, 26, PINK)
    draw_heart(880, 420, 30, PINK)
    draw_heart(905, 620, 20, PINK_DARK)


def write_png(path, width, height, rgb):
    """Minimal PNG encoder: 8-bit RGB, zlib, filter 0 per scanline."""
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw.extend(rgb[y * stride:(y + 1) * stride])
    comp = zlib.compress(bytes(raw), 9)

    def chunk(ctype, data):
        c = struct.pack(">I", len(data)) + ctype + data
        c += struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
        return c

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw_background()
    draw_yarn()
    draw_box()
    draw_tail()
    draw_body()
    draw_head()
    draw_floating_hearts()
    out = os.environ.get("ENTRY_PNG", "/output/entry.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    size = write_png(out, W, H, canvas)
    print(f"wrote {out}: {W}x{H} PNG, {size} bytes")


if __name__ == "__main__":
    main()
