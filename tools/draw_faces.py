"""Draw the layered 2D face sprites (Ninjago-style printed faces) from the character sheet.

Each character's face is four layers (base, eyes, brows, mouth). Every layer is a 4x4 atlas
of 512 px cells; a cell is one drawn state. Shapes use the sheet's own SVG coordinates, so the
3D faces match the 2D design exactly. Shapes are signed-distance fields, anti-aliased per pixel.

Run with Blender's Python (it ships numpy):
  /Applications/Blender.app/Contents/Resources/5.3/python/bin/python3.13 tools/draw_faces.py
Writes assets/faces/<char>_<layer>.png and assets/faces/faces.json.
"""
import json, os, struct, zlib
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "faces")
N, GRID = 512, 4
INK, WHITE, PINK = "#1F2340", "#FFFFFF", "#FF6FA5"


def rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


class Cell:
    """One sprite cell covering the square [x0, x0+W] x [y0, y0+W] in sheet units (y down)."""

    def __init__(self, x0, y0, W):
        self.px = W / N
        g = (np.arange(N) + 0.5) * self.px
        self.X, self.Y = np.meshgrid(x0 + g, y0 + g)
        self.C = np.zeros((N, N, 3))
        self.A = np.zeros((N, N))

    # --- signed distance primitives (negative inside)
    def ellipse(self, cx, cy, rx, ry, rot=0.0):
        x, y = self.X - cx, self.Y - cy
        if rot:
            c, s = np.cos(np.radians(rot)), np.sin(np.radians(rot))
            x, y = c * x + s * y, -s * x + c * y
        k0 = np.hypot(x / rx, y / ry)
        k1 = np.hypot(x / rx ** 2, y / ry ** 2) + 1e-9
        return k0 * (k0 - 1) / k1

    def circle(self, cx, cy, r):
        return np.hypot(self.X - cx, self.Y - cy) - r

    def stroke(self, pts, w):
        d = np.full(self.X.shape, 1e9)
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            px, py, vx, vy = self.X - ax, self.Y - ay, bx - ax, by - ay
            t = np.clip((px * vx + py * vy) / (vx * vx + vy * vy + 1e-9), 0, 1)
            d = np.minimum(d, np.hypot(px - t * vx, py - t * vy))
        return d - w / 2

    def gt(self, y):  # region below the line y (larger y)
        return y - self.Y

    def lt(self, y):  # region above the line y
        return self.Y - y

    # --- paint
    def paint(self, d, hexc, alpha=1.0):
        a = np.clip(0.5 - d / self.px, 0, 1) * alpha
        self.C = self.C * (1 - a[..., None]) + rgb(hexc) * a[..., None]
        self.A = self.A * (1 - a) + a

    def rgba(self):
        a = self.A[..., None]
        c = np.where(a > 0, self.C / np.maximum(a, 1e-6), 0)
        return np.concatenate([c, a], axis=2)


def qbez(p0, p1, p2, n=28):
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2 = map(np.array, (p0, p1, p2))
    return list(map(tuple, (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t * t * p2))


def mirror(pts, axis):
    return [(2 * axis - x, y) for x, y in pts]


inter, union = np.maximum, np.minimum


def write_png(path, img):
    h, w, _ = img.shape
    data = (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)
    raw = b"".join(b"\x00" + data[r].tobytes() for r in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def atlas(cells):
    img = np.zeros((N * GRID, N * GRID, 4))
    for i, c in enumerate(cells):
        r, k = divmod(i, GRID)
        img[r * N:(r + 1) * N, k * N:(k + 1) * N] = c.rgba()
    return img


# =============================================================== Bit (sheet viewBox 0 0 200 230)
BIT_REGION = (30, 60, 140)   # face cell covers x 30..170, y 60..200 in sheet units
EL, ER = 78, 122             # eye centres


def bit_base(c):
    for x in (60, 140):
        c.paint(c.ellipse(x, 146, 10, 6), PINK, 0.6)
    c.paint(c.ellipse(66, 88, 15, 8, rot=-32), WHITE, 0.55)


def oval_eyes(c, y=120, rx=10, ry=14, hl=3.5, hly=-6, hlx=3):
    for x in (EL, ER):
        c.paint(c.ellipse(x, y, rx, ry), INK)
        c.paint(c.circle(x + hlx, y + hly, hl), WHITE)


def bit_eyes():
    out = {}
    c = Cell(*BIT_REGION); oval_eyes(c); out["happy"] = c
    c = Cell(*BIT_REGION)
    for x in (EL, ER):
        c.paint(c.stroke(qbez((x - 10, 119), (x, 126), (x + 10, 119)), 4.5), INK)
    out["blink"] = c
    c = Cell(*BIT_REGION)
    for x in (76, 124):
        c.paint(c.circle(x, 116, 17), WHITE)
        c.paint(np.abs(c.circle(x, 116, 17)) - 2.2, INK)
        c.paint(c.circle(x, 117, 5), INK)
    out["panic"] = c
    c = Cell(*BIT_REGION); oval_eyes(c, y=118, rx=9, ry=12, hly=-8, hlx=2); out["look_up"] = c
    c = Cell(*BIT_REGION)
    c.paint(c.stroke(qbez((66, 121), (78, 109), (90, 121)), 5), INK)
    c.paint(c.ellipse(ER, 119, 10, 13), INK); c.paint(c.circle(ER + 3, 113, 3.5), WHITE)
    out["wink"] = c
    c = Cell(*BIT_REGION)
    c.paint(c.stroke([(68, 120), (88, 120)], 5), INK); c.paint(c.stroke([(112, 120), (132, 120)], 5), INK)
    out["frozen"] = c
    c = Cell(*BIT_REGION)
    for x in (EL, ER):
        c.paint(c.stroke(qbez((x - 11, 125), (x, 107), (x + 11, 125)), 5.5), INK)
    out["excited"] = c
    c = Cell(*BIT_REGION)
    for x in (EL, ER):
        c.paint(c.ellipse(x, 118, 12, 16), INK)
        c.paint(c.circle(x + 4, 111, 4.5), WHITE); c.paint(c.circle(x - 4, 126, 2.2), WHITE)
    out["wonder"] = c
    c = Cell(*BIT_REGION)
    for x in (EL, ER):
        c.paint(inter(c.ellipse(x, 121, 10, 13), c.gt(116)), INK)
        c.paint(c.stroke([(x - 12, 116), (x + 12, 116)], 4), INK)
        c.paint(c.circle(x + 3, 121, 3), WHITE)
    out["half"] = c
    c = Cell(*BIT_REGION)
    c.paint(c.stroke([(68, 110), (87, 119), (68, 128)], 5), INK)
    c.paint(c.stroke([(132, 110), (113, 119), (132, 128)], 5), INK)
    out["squeeze"] = c
    return out


def bit_brows():
    out = {"none": Cell(*BIT_REGION)}
    c = Cell(*BIT_REGION)
    c.paint(c.stroke(qbez((58, 90), (74, 80), (90, 90)), 5), INK)
    c.paint(c.stroke(qbez((110, 90), (126, 80), (142, 90)), 5), INK)
    out["raised"] = c
    c = Cell(*BIT_REGION); c.paint(c.stroke(qbez((110, 96), (124, 86), (138, 96)), 5), INK); out["one_up"] = c
    c = Cell(*BIT_REGION)
    c.paint(c.stroke(qbez((110, 96), (124, 90), (136, 97)), 5), INK)
    c.paint(c.stroke([(66, 101), (88, 103)], 4.5), INK)
    out["skeptic"] = c
    c = Cell(*BIT_REGION)
    c.paint(c.stroke([(64, 95), (88, 104)], 5), INK); c.paint(c.stroke([(136, 95), (112, 104)], 5), INK)
    out["angry"] = c
    c = Cell(*BIT_REGION)
    c.paint(c.stroke([(64, 103), (88, 95)], 5), INK); c.paint(c.stroke([(136, 103), (112, 95)], 5), INK)
    out["worried"] = c
    c = Cell(*BIT_REGION)
    for x in (EL, ER):
        c.paint(c.stroke(qbez((x - 9, 99), (x, 94), (x + 9, 99)), 4), INK)
    out["soft"] = c
    return out


def open_d(c, cy, rx, ry, tongue=True, cx=100):
    m = inter(c.ellipse(cx, cy, rx, ry), c.gt(cy))
    c.paint(m, INK)
    if tongue:
        c.paint(inter(c.ellipse(cx, cy + ry * 0.72, rx * 0.58, ry * 0.32), m), PINK)
    return m


def bit_mouths():
    out = {}
    c = Cell(*BIT_REGION); c.paint(c.stroke(qbez((84, 150), (100, 167), (116, 150)), 5), INK); out["smile"] = c
    c = Cell(*BIT_REGION); c.paint(c.stroke(qbez((88, 152), (100, 157), (112, 152)), 5), INK); out["pressed"] = c
    c = Cell(*BIT_REGION); open_d(c, 149, 10, 10); out["open_s"] = c
    c = Cell(*BIT_REGION); open_d(c, 147, 14, 16); out["open_m"] = c
    c = Cell(*BIT_REGION); open_d(c, 145, 17, 22); out["open_l"] = c
    for name, (cy, rx, ry) in {"o_s": (158, 8, 10), "o_l": (162, 13, 17)}.items():
        c = Cell(*BIT_REGION)
        m = c.ellipse(100, cy, rx, ry); c.paint(m, INK)
        c.paint(inter(c.ellipse(100, cy + ry * 0.6, rx * 0.6, ry * 0.32), m), PINK)
        out[name] = c
    c = Cell(*BIT_REGION)
    g = inter(c.ellipse(102, 145, 22, 17), c.gt(145)); c.paint(g, WHITE); c.paint(np.abs(g) - 2.5, INK)
    out["grin"] = c
    c = Cell(*BIT_REGION)
    g = inter(c.ellipse(102, 144, 21, 21), c.gt(144)); c.paint(g, INK)
    c.paint(inter(g, c.lt(151)), WHITE)
    c.paint(inter(c.ellipse(102, 160, 10, 5), g), PINK); c.paint(np.abs(g) - 2.2, INK)
    out["grin_open"] = c
    c = Cell(*BIT_REGION)
    c.paint(c.stroke(qbez((86, 154), (94, 149), (102, 154)) + qbez((102, 154), (109, 158), (114, 152)), 5), INK)
    out["wavy"] = c
    c = Cell(*BIT_REGION); c.paint(c.stroke([(88, 154), (112, 154)], 5), INK); out["flat"] = c
    c = Cell(*BIT_REGION)
    m = inter(c.ellipse(100, 161, 16, 18), c.gt(148)); c.paint(m, INK)
    c.paint(inter(c.ellipse(100, 172, 9, 5), m), PINK)
    out["wail"] = c
    c = Cell(*BIT_REGION); c.paint(c.stroke(qbez((86, 158), (100, 147), (114, 158)), 5), INK); out["frown"] = c
    return out


# =============================================================== the kid (sheet: head circle r42 at 80,68)
KID_REGION = (38, 26, 84)
KL, KR = 66, 94


def kid_eyes():
    out = {}
    c = Cell(*KID_REGION)
    for x in (KL, KR):
        c.paint(c.ellipse(x, 72, 5, 7), INK); c.paint(c.circle(x + 1.6, 69.5, 1.7), WHITE)
    out["normal"] = c
    c = Cell(*KID_REGION)
    for x in (KL, KR):
        c.paint(c.stroke(qbez((x - 5, 73), (x, 76.5), (x + 5, 73)), 3), INK)
    out["blink"] = c
    c = Cell(*KID_REGION)
    for x in (KL, KR):
        c.paint(c.ellipse(x, 71, 6, 8.5), INK); c.paint(c.circle(x + 2, 68, 2.1), WHITE)
    out["wide"] = c
    c = Cell(*KID_REGION)
    for x in (KL, KR):
        c.paint(c.stroke(qbez((x - 5.5, 74), (x, 66), (x + 5.5, 74)), 3.2), INK)
    out["happy"] = c
    c = Cell(*KID_REGION)
    for x in (KL, KR):
        c.paint(inter(c.ellipse(x, 73, 5.5, 6.5), c.gt(70)), INK)
        c.paint(c.stroke([(x - 6, 70), (x + 6, 70)], 2.6), INK)
    out["squint"] = c
    return out


def kid_brows():
    out = {"none": Cell(*KID_REGION)}
    c = Cell(*KID_REGION)
    for x in (KL, KR):
        c.paint(c.stroke(qbez((x - 7, 59), (x, 56), (x + 7, 59)), 3), INK)
    out["neutral"] = c
    c = Cell(*KID_REGION)
    c.paint(c.stroke([(58, 56), (72, 61)], 3.5), INK); c.paint(c.stroke([(102, 56), (88, 61)], 3.5), INK)
    out["angry"] = c
    c = Cell(*KID_REGION)
    c.paint(c.stroke(qbez((59, 60), (66, 58), (73, 60)), 3), INK)
    c.paint(c.stroke(qbez((87, 55), (94, 49), (101, 55)), 3), INK)
    out["curious"] = c
    c = Cell(*KID_REGION)
    c.paint(c.stroke([(59, 61), (72, 56)], 3), INK); c.paint(c.stroke([(101, 61), (88, 56)], 3), INK)
    out["worried"] = c
    return out


def kid_mouths():
    out = {}
    c = Cell(*KID_REGION); c.paint(c.stroke(qbez((73, 89), (80, 95), (87, 89)), 3), INK); out["smile"] = c
    c = Cell(*KID_REGION); c.paint(c.stroke(qbez((74, 91), (80, 93.5), (86, 91)), 3), INK); out["pressed"] = c
    for name, (cy, rx, ry) in {"open_s": (92, 4.5, 4), "open_m": (93, 6, 6.5), "o": (92, 6, 7)}.items():
        c = Cell(*KID_REGION)
        m = c.ellipse(80, cy, rx, ry); c.paint(m, INK)
        c.paint(inter(c.ellipse(80, cy + ry * 0.6, rx * 0.62, ry * 0.36), m), PINK)
        out[name] = c
    c = Cell(*KID_REGION); open_d(c, 90, 8, 10, cx=80); out["open_l"] = c
    c = Cell(*KID_REGION)
    g = inter(c.ellipse(80, 88, 11, 12), c.gt(88)); c.paint(g, INK)
    c.paint(inter(g, c.lt(92)), WHITE); c.paint(inter(c.ellipse(80, 97, 6, 3), g), PINK)
    out["shout"] = c
    return out


def kid_base():
    c = Cell(*KID_REGION)
    for x in (58, 102):
        c.paint(c.ellipse(x, 84, 6, 3.6), PINK, 0.35)
    return {"base": c}


def main():
    os.makedirs(OUT, exist_ok=True)
    meta = {
        "bit": {"region": BIT_REGION, "sheet_scale_m": 0.00625, "layers": {}},
        "kid": {"region": KID_REGION, "sheet_scale_m": 0.24 / 42, "layers": {}},
    }
    sets = {
        "bit": {"base": {"base": (lambda c: (bit_base(c), c)[1])(Cell(*BIT_REGION))},
                "eyes": bit_eyes(), "brows": bit_brows(), "mouth": bit_mouths()},
        "kid": {"base": kid_base(), "eyes": kid_eyes(), "brows": kid_brows(), "mouth": kid_mouths()},
    }
    for char, layers in sets.items():
        for layer, cells in layers.items():
            assert len(cells) <= GRID * GRID, (char, layer)
            write_png(os.path.join(OUT, f"{char}_{layer}.png"), atlas(list(cells.values())))
            meta[char]["layers"][layer] = {name: i for i, name in enumerate(cells)}
    json.dump(meta, open(os.path.join(OUT, "faces.json"), "w"), indent=1)
    for char in meta:
        print(char, {k: list(v) for k, v in meta[char]["layers"].items()})


if __name__ == "__main__":
    main()
