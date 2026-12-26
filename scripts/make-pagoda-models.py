#!/usr/bin/env python3
"""Generate assets/temple-pagoda-5.glb and assets/temple-pagoda-3.glb (#842).

Run from the repository root: python3 scripts/make-pagoda-models.py

The distant red pagodas round the Temple map. Each stands on a stone
podium that reaches well below its terrace, so its foot is buried in the
levelled ground rather than balanced on a slope. Every storey has a
vermilion frame of posts and beams round pale plaster panels, a door on
each face, stepped brackets and rafters under a curved tile roof whose
corners turn up, and the upper storeys a railed balcony. A bronze spire
of nine rings and a jewel crowns the top.

Origin: the centre of the terrace the podium stands on (y = 0). The front
(steps and the main door) faces local +Z. One unit is one metre at scale 1.
Pure Python, no dependencies, so the models regenerate byte for byte.
"""

import json
import math
import struct
from pathlib import Path

# Materials: colour lives in COLOR_0, so each factor is white.
MATERIALS = [
    ("Weathered granite", 0.0, 0.92),
    ("Lime plaster", 0.0, 0.9),
    ("Vermilion lacquer and timber", 0.02, 0.62),
    ("Grey ceramic tiles", 0.03, 0.55),
    ("Patinated bronze", 0.6, 0.45),
]
STONE, PLASTER, LACQUER, TILE, BRONZE = range(5)

GRANITE = (0x8E, 0x8B, 0x80)
GRANITE_DARK = (0x6C, 0x6B, 0x62)
MOSS = (0x5E, 0x6A, 0x3E)
CREAM = (0xD8, 0xCC, 0xB2)
VERMILION = (0xA8, 0x3E, 0x2E)
DEEP_RED = (0x7A, 0x2C, 0x22)
OCHRE = (0xC9, 0xA9, 0x5C)  # painted rafter and bracket ends
TILE_GREY = (0x4A, 0x52, 0x52)
TILE_DARK = (0x35, 0x3B, 0x3C)
VERDIGRIS = (0x6F, 0x84, 0x6C)
GILT = (0x9A, 0x82, 0x48)


def lin(c, shade=1.0):
    """sRGB 0-255 to linear vertex colour, darkened by `shade`."""
    out = []
    for v in c:
        s = v / 255.0
        s = s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4
        out.append(max(0.0, min(1.0, s * shade)))
    return out


def jitter(p, amount):
    """Deterministic per-position tone variation in [1 - amount, 1 + amount]."""
    h = math.sin(p[0] * 12.9898 + p[1] * 78.233 + p[2] * 37.719) * 43758.5453
    return 1.0 + amount * (2.0 * (h - math.floor(h)) - 1.0)


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    length = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2) or 1.0
    return (a[0] / length, a[1] / length, a[2] / length)


class Model:
    def __init__(self):
        self.parts = [{"pos": [], "nrm": [], "col": [], "idx": []} for _ in MATERIALS]

    def quad(self, mat, a, b, c, d, color, shade=1.0, var=0.06):
        """A flat quad a-b-c-d, counter-clockwise seen from the front."""
        n = norm(cross(sub(b, a), sub(d, a)))
        self.quad4(mat, (a, b, c, d), (n, n, n, n), [lin(color, shade * jitter(p, var)) for p in (a, b, c, d)])

    def quad4(self, mat, ps, ns, cs):
        """Four shared vertices, two triangles (0, 1, 2) and (0, 2, 3)."""
        part = self.parts[mat]
        base = len(part["pos"])
        part["pos"] += list(ps)
        part["nrm"] += list(ns)
        part["col"] += list(cs)
        part["idx"] += [base, base + 1, base + 2, base, base + 2, base + 3]

    def box(self, mat, c, h, color, yaw=0.0, shade=1.0, bottom=False, var=0.06, foot=1.0):
        """An axis box centred at c with half extents h, turned `yaw` about Y.
        `foot` darkens the lower vertices (contact shadow)."""
        cy, sy = math.cos(yaw), math.sin(yaw)

        def P(x, y, z):
            x, z = x * h[0], z * h[2]
            return (c[0] + x * cy + z * sy, c[1] + y * h[1], c[2] - x * sy + z * cy)

        faces = [
            ((1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1)),
            ((-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)),
            ((-1, 1, 1), (1, 1, 1), (1, 1, -1), (-1, 1, -1)),
            ((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)),
            ((1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)),
        ]
        if bottom:
            faces.append(((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)))
        for f in faces:
            pts = [P(*v) for v in f]
            n = norm(cross(sub(pts[1], pts[0]), sub(pts[3], pts[0])))
            cols = [lin(color, shade * jitter(p, var) * (foot if v[1] < 0 else 1.0)) for p, v in zip(pts, f)]
            self.quad4(mat, pts, (n, n, n, n), cols)

    def revolve(self, mat, profile, color, segs=16, y0=0.0, shade=1.0):
        """A surface of revolution about the Y axis from (radius, y) pairs,
        bottom to top, with smooth normals."""
        rings = []
        for i, (r, y) in enumerate(profile):
            a = profile[max(i - 1, 0)]
            b = profile[min(i + 1, len(profile) - 1)]
            dr, dy = b[0] - a[0], b[1] - a[1]
            nr, ny = dy, -dr  # outward normal in the (r, y) plane
            length = math.hypot(nr, ny) or 1.0
            rings.append((r, y + y0, nr / length, ny / length))
        for i in range(len(rings) - 1):
            r0, ya, nr0, ny0 = rings[i]
            r1, yb, nr1, ny1 = rings[i + 1]
            for s in range(segs):
                t0, t1 = 2 * math.pi * s / segs, 2 * math.pi * (s + 1) / segs
                p = [(r0 * math.sin(t0), ya, r0 * math.cos(t0)), (r0 * math.sin(t1), ya, r0 * math.cos(t1)),
                     (r1 * math.sin(t1), yb, r1 * math.cos(t1)), (r1 * math.sin(t0), yb, r1 * math.cos(t0))]
                n = [(nr0 * math.sin(t0), ny0, nr0 * math.cos(t0)), (nr0 * math.sin(t1), ny0, nr0 * math.cos(t1)),
                     (nr1 * math.sin(t1), ny1, nr1 * math.cos(t1)), (nr1 * math.sin(t0), ny1, nr1 * math.cos(t0))]
                self.quad4(mat, p, n, [lin(color, shade * jitter(q, 0.04)) for q in p])

    def torus(self, mat, y, major, minor, color, segs=16, sides=6):
        profile = [(major + minor * math.cos(a), minor * math.sin(a))
                   for a in (-math.pi / 2 + math.pi * 2 * k / sides for k in range(sides + 1))]
        # A closed tube: revolve its circular cross-section.
        self.revolve(mat, profile, color, segs, y0=y)

    # -- glTF ---------------------------------------------------------------------------

    def glb(self, name):
        blob = bytearray()
        views, accessors, prims = [], [], []

        def add(data, fmt, count, ctype, kind, target, minmax=False):
            while len(blob) % 4:
                blob.append(0)
            off = len(blob)
            blob.extend(data)
            views.append({"buffer": 0, "byteOffset": off, "byteLength": len(data), "target": target})
            acc = {"bufferView": len(views) - 1, "componentType": ctype, "count": count, "type": kind}
            if minmax:
                acc["min"], acc["max"] = minmax
            accessors.append(acc)
            return len(accessors) - 1

        for m, part in enumerate(self.parts):
            if not part["idx"]:
                continue
            pos = [tuple(round(v, 4) + 0.0 for v in p) for p in part["pos"]]
            lo = [min(p[i] for p in pos) for i in range(3)]
            hi = [max(p[i] for p in pos) for i in range(3)]
            fl = lambda rows: b"".join(struct.pack("<%df" % len(r), *r) for r in rows)  # noqa: E731
            pa = add(fl(pos), None, len(pos), 5126, "VEC3", 34962, (lo, hi))
            na = add(fl([tuple(round(v, 4) + 0.0 for v in n) for n in part["nrm"]]), None, len(pos), 5126,
                     "VEC3", 34962)
            ca = add(fl([tuple(round(v, 4) + 0.0 for v in c) for c in part["col"]]), None, len(pos), 5126,
                     "VEC3", 34962)
            ia = add(struct.pack("<%dI" % len(part["idx"]), *part["idx"]), None, len(part["idx"]), 5125,
                     "SCALAR", 34963)
            prims.append({"attributes": {"POSITION": pa, "NORMAL": na, "COLOR_0": ca}, "indices": ia,
                          "material": m})
        doc = {
            "asset": {"version": "2.0", "generator": "First Contact original scene models"},
            "scene": 0,
            "scenes": [{"nodes": [0]}],
            "nodes": [{"name": name, "mesh": 0}],
            "meshes": [{"name": name, "primitives": prims}],
            "materials": [{"name": n, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1],
                                                              "metallicFactor": metal, "roughnessFactor": rough}}
                          for (n, metal, rough) in MATERIALS],
            "accessors": accessors,
            "bufferViews": views,
            "buffers": [{"byteLength": len(blob)}],
        }
        js = json.dumps(doc, separators=(",", ":")).encode()
        js += b" " * (-len(js) % 4)
        while len(blob) % 4:
            blob.append(0)
        out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob))
        out += struct.pack("<II", len(js), 0x4E4F534A) + js
        out += struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)
        return out

    def triangles(self):
        return sum(len(p["idx"]) // 3 for p in self.parts)


# --- The pagoda ---------------------------------------------------------------------------

PODIUM = 5.6  # podium half-width
PODIUM_TOP = 1.05
BURIED = 2.6  # how far the foundation reaches below the terrace


def podium(m):
    # Foundation courses: rough, mossy granite, buried well into the terrace
    # so no slope or blend of the ground can show daylight under the tower.
    m.box(STONE, (0, -BURIED / 2 + 0.1, 0), (PODIUM + 0.45, BURIED / 2 + 0.1, PODIUM + 0.45), GRANITE_DARK,
          var=0.1, foot=0.7)
    # Moss creeps up the foot of the dressed courses.
    m.box(STONE, (0, 0.14, 0), (PODIUM + 0.18, 0.08, PODIUM + 0.18), MOSS, var=0.12)
    # Dressed ashlar courses, each a little set back.
    for k, (y0, y1, inset) in enumerate(((0.0, 0.34, 0.0), (0.34, 0.66, 0.05), (0.66, 0.92, 0.1))):
        h = PODIUM - inset
        m.box(STONE, (0, (y0 + y1) / 2, 0), (h, (y1 - y0) / 2, h), GRANITE, shade=1.0 - 0.04 * (k % 2), var=0.08)
    # A projecting coping slab.
    m.box(STONE, (0, (0.92 + PODIUM_TOP) / 2, 0), (PODIUM + 0.12, (PODIUM_TOP - 0.92) / 2, PODIUM + 0.12),
          GRANITE, shade=1.08, var=0.05)
    # Steps up the front, with a low cheek wall on each side.
    steps = 5
    for i in range(steps):
        y1 = PODIUM_TOP * (i + 1) / steps
        depth = 0.36 * (steps - i)
        m.box(STONE, (0, y1 / 2, PODIUM + depth / 2), (1.25, y1 / 2, depth / 2), GRANITE, shade=0.95, var=0.07)
    for side in (-1, 1):
        m.box(STONE, (side * 1.42, PODIUM_TOP / 2 + 0.06, PODIUM + 0.9), (0.17, PODIUM_TOP / 2 + 0.06, 0.9),
              GRANITE_DARK, var=0.08)
    # Lantern-like stone posts flank the steps.
    for side in (-1, 1):
        x, z = side * 2.3, PODIUM + 1.1
        m.box(STONE, (x, 0.45, z), (0.22, 0.45, 0.22), GRANITE, var=0.08)
        m.box(STONE, (x, 1.0, z), (0.34, 0.1, 0.34), GRANITE_DARK, var=0.05)
        m.box(STONE, (x, 1.22, z), (0.2, 0.12, 0.2), CREAM, shade=0.8)
        m.box(STONE, (x, 1.42, z), (0.4, 0.08, 0.4), GRANITE_DARK, var=0.05)
        m.box(STONE, (x, 1.56, z), (0.12, 0.08, 0.12), GRANITE, var=0.05)


def side_frames(yaw):
    """Rotate a local (a, z) point on the face looking along +Z by yaw."""
    c, s = math.cos(yaw), math.sin(yaw)
    return lambda a, y, z: (a * c + z * s, y, -a * s + z * c)


def walls(m, y0, half, h, door_dark=False):
    """One storey's walls: plaster panels framed by vermilion posts and beams,
    a door in the middle bay of each face, lattice windows beside it."""
    wall_h = h * 0.64
    m.box(PLASTER, (0, y0 + wall_h / 2, 0), (half - 0.14, wall_h / 2, half - 0.14), CREAM, var=0.05, foot=0.82)
    # Sill and head beams all round.
    m.box(LACQUER, (0, y0 + 0.1, 0), (half, 0.1, half), VERMILION, foot=0.8)
    m.box(LACQUER, (0, y0 + wall_h - 0.14, 0), (half + 0.04, 0.14, half + 0.04), VERMILION)
    m.box(LACQUER, (0, y0 + wall_h * 0.55, 0), (half - 0.07, 0.06, half - 0.07), VERMILION, shade=0.9)
    bays = (-half, -half / 3, half / 3, half)
    for face in range(4):
        f = side_frames(face * math.pi / 2)
        for a in bays:
            if a in (-half, half) and face % 2:
                continue  # corner posts are shared; place them once
            x, y, z = f(a, y0 + wall_h / 2, half - 0.06)
            m.box(LACQUER, (x, y, z), (0.17, wall_h / 2, 0.17), VERMILION, yaw=face * math.pi / 2, foot=0.85)
        # The door: two vermilion leaves with dark studded rails.
        door_h = wall_h * 0.78
        for leaf in (-1, 1):
            x, y, z = f(leaf * half / 6.6, y0 + 0.2 + door_h / 2, half - 0.1)
            m.box(LACQUER, (x, y, z), (half / 6.6 - 0.03, door_h / 2, 0.05), DEEP_RED if door_dark else VERMILION,
                  yaw=face * math.pi / 2, shade=0.85)
            for rail in (0.25, 0.75):
                x, y, z = f(leaf * half / 6.6, y0 + 0.2 + door_h * rail, half - 0.04)
                m.box(LACQUER, (x, y, z), (half / 6.6 - 0.06, 0.035, 0.03), OCHRE, yaw=face * math.pi / 2,
                      shade=0.7)
        # Lattice windows in the side bays: dark openings behind vertical bars.
        for a in (-2 * half / 3, 2 * half / 3):
            win_w, win_h = half / 3 - 0.35, wall_h * 0.32
            x, y, z = f(a, y0 + wall_h * 0.62, half - 0.11)
            m.box(PLASTER, (x, y, z), (win_w, win_h / 2, 0.03), TILE_DARK, yaw=face * math.pi / 2, shade=0.6)
            bars = 5
            for i in range(bars):
                aa = a - win_w + (i + 0.5) * 2 * win_w / bars
                x, y, z = f(aa, y0 + wall_h * 0.62, half - 0.07)
                m.box(LACQUER, (x, y, z), (0.03, win_h / 2, 0.03), VERMILION, yaw=face * math.pi / 2)
            x, y, z = f(a, y0 + wall_h * 0.62, half - 0.08)
            m.box(LACQUER, (x, y, z), (win_w + 0.06, win_h / 2 + 0.05, 0.02), VERMILION, yaw=face * math.pi / 2,
                  shade=0.9)
    return y0 + wall_h


def brackets(m, y0, half):
    """Three stepped bracket courses carry the eaves out from the wall,
    their block ends picked out in ochre."""
    y = y0
    for step in range(3):
        reach = half + 0.22 * (step + 1)
        m.box(LACQUER, (0, y + 0.1, 0), (reach, 0.1, reach), VERMILION if step % 2 == 0 else DEEP_RED,
              shade=0.85 - 0.08 * step)
        y += 0.2
        for face in range(4):
            f = side_frames(face * math.pi / 2)
            for a in (-half, -half / 3, half / 3, half):
                x, yy, z = f(a * 0.98, y + 0.06, reach + 0.08)
                m.box(LACQUER, (x, yy, z), (0.12, 0.06, 0.1), OCHRE, yaw=face * math.pi / 2, shade=0.75)
    return y + 0.12


def roof(m, y_eave, eave, y_top, top, lift=0.55, rows=5, cols=8):
    """A hipped tile roof: four panels from the eave square (half `eave` at
    `y_eave`) up to the top square, sagging between, its corners turned up.
    Tile ribs run down each panel; rolled tiles cap the hips."""

    def surface(s, t):
        """Panel point: s in [-1, 1] along the eave, t in [0, 1] up the slope."""
        half = eave + (top - eave) * t
        a = s * half
        sag = t ** 1.55
        y = y_eave + (y_top - y_eave) * sag
        y += lift * (abs(s) ** 4) * (1 - t) ** 1.6
        return a, y, half

    thick = 0.26
    for face in range(4):
        f = side_frames(face * math.pi / 2)
        grid = [[surface(-1 + 2 * i / cols, j / rows) for i in range(cols + 1)] for j in range(rows + 1)]
        for j in range(rows):
            for i in range(cols):
                a0, y00, z0 = grid[j][i]
                a1, y10, _ = grid[j][i + 1]
                a2, y11, z1 = grid[j + 1][i + 1]
                a3, y01, _ = grid[j + 1][i]
                shade = 0.9 + 0.1 * (j / rows)
                m.quad(TILE, f(a0, y00, z0), f(a1, y10, z0), f(a2, y11, z1), f(a3, y01, z1), TILE_GREY,
                       shade=shade, var=0.08)
                # Soffit under the eave, a shadowed, lacquered underside.
                m.quad(LACQUER, f(a3, y01 - thick, z1), f(a2, y11 - thick, z1), f(a1, y10 - thick, z0),
                       f(a0, y00 - thick, z0), DEEP_RED, shade=0.55, var=0.05)
        # Fascia: the thick eave edge.
        for i in range(cols):
            a0, y0, z0 = grid[0][i]
            a1, y1, _ = grid[0][i + 1]
            m.quad(TILE, f(a0, y0 - thick, z0), f(a1, y1 - thick, z0), f(a1, y1 + 0.04, z0), f(a0, y0 + 0.04, z0),
                   TILE_DARK, var=0.04)
        # Tile ribs (round tiles) down the slope.
        ribs = int(2 * eave / 0.75)
        for r in range(1, ribs):
            s = -1 + 2 * r / ribs
            prev = None
            for j in range(rows + 1):
                t = j / rows
                a, y, z = surface(s, t)
                if abs(a) > (eave + (top - eave) * t) - 0.15:
                    prev = None
                    continue
                cur = (a, y, z)
                if prev:
                    pa, py, pz = prev
                    # The rib's two flanks (wound so each faces outward) and its crown.
                    m.quad(TILE, f(pa + 0.07, py + 0.01, pz), f(a + 0.07, y + 0.01, z),
                           f(a + 0.04, y + 0.09, z), f(pa + 0.04, py + 0.09, pz), TILE_DARK, var=0.05)
                    m.quad(TILE, f(pa - 0.04, py + 0.09, pz), f(a - 0.04, y + 0.09, z),
                           f(a - 0.07, y + 0.01, z), f(pa - 0.07, py + 0.01, pz), TILE_DARK, var=0.05)
                    m.quad(TILE, f(pa - 0.04, py + 0.09, pz), f(a - 0.04, y + 0.09, z), f(a + 0.04, y + 0.09, z),
                           f(pa + 0.04, py + 0.09, pz), TILE_GREY, shade=1.12, var=0.05)
                prev = cur
        # Rafters: square timbers under the eave with ochre-painted ends.
        n = int(2 * eave / 0.6)
        for r in range(1, n):
            s = -1 + 2 * r / n
            a, y, z = surface(s, 0.0)
            depth = eave - top
            if abs(a) > top + 0.2 + (1 - 0.15) * depth:
                continue
            x0, y0, z0 = f(a * 0.985, y - thick - 0.09, z - 0.2)
            m.box(LACQUER, (x0, y0, z0), (0.06, 0.07, 0.2), OCHRE, yaw=face * math.pi / 2, shade=0.85)
    # Hip rolls up each corner, and a turned-up end tile at the eave.
    for cx, cz in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
        prev = None
        for j in range(rows + 1):
            t = j / rows
            a, y, half = surface(1.0, t)
            p = (cx * half, y + 0.1, cz * half)
            if prev:
                mid = tuple((p[k] + prev[k]) / 2 for k in range(3))
                length = math.dist(p, prev)
                yaw = math.atan2(cx, cz)
                m.box(TILE, mid, (0.11, 0.11, length / 2 + 0.03), TILE_DARK, yaw=yaw, var=0.04)
            prev = p
        a, y, half = surface(1.0, 0.0)
        m.box(TILE, (cx * (half + 0.05), y + 0.2, cz * (half + 0.05)), (0.17, 0.22, 0.17), TILE_DARK,
              yaw=math.pi / 4, var=0.04)
        # A small bronze bell hangs from each corner.
        bx, by, bz = cx * (half - 0.15), y - thick - 0.15, cz * (half - 0.15)
        bell(m, bx, by, bz)
    # Close the top of the roof.
    y_cap = surface(0, 1.0)[1]
    m.box(TILE, (0, y_cap + 0.06, 0), (top + 0.05, 0.08, top + 0.05), TILE_DARK, var=0.04)


def bell(m, x, y, z):
    segs = 6
    profile = [(0.0, -0.34), (0.12, -0.33), (0.1, -0.16), (0.05, -0.04), (0.0, 0.0)]
    part_before = [len(p["pos"]) for p in m.parts]
    m.revolve(BRONZE, profile, VERDIGRIS, segs=segs)
    # Move the freshly built bell to its corner.
    part = m.parts[BRONZE]
    for i in range(part_before[BRONZE], len(part["pos"])):
        px, py, pz = part["pos"][i]
        part["pos"][i] = (px + x, py + y, pz + z)


def balcony(m, y, half):
    """A railed walkway round an upper storey, standing on the roof below."""
    m.box(LACQUER, (0, y - 0.06, 0), (half, 0.06, half), DEEP_RED, shade=0.8)
    for face in range(4):
        f = side_frames(face * math.pi / 2)
        posts = max(3, int(2 * half / 0.9))
        for i in range(posts + 1):
            a = -half + 2 * half * i / posts
            if i == posts:
                continue
            x, yy, z = f(a, y + 0.4, half - 0.05)
            m.box(LACQUER, (x, yy, z), (0.05, 0.4, 0.05), VERMILION, yaw=face * math.pi / 2)
        for rail_y, h in ((y + 0.78, 0.05), (y + 0.4, 0.03), (y + 0.1, 0.04)):
            x, yy, z = f(0, rail_y, half - 0.05)
            m.box(LACQUER, (x, yy, z), (half, h, 0.05), VERMILION, yaw=face * math.pi / 2, shade=0.95)


def spire(m, y0, tall):
    """The sorin: a stone-coloured base, inverted bowl, lotus collar, nine
    rings, a flame screen and the jewel on top, all patinated bronze."""
    m.box(BRONZE, (0, y0 + 0.25, 0), (0.6, 0.25, 0.6), VERDIGRIS, shade=0.8)
    m.revolve(BRONZE, [(0.62, 0.0), (0.6, 0.18), (0.45, 0.36), (0.18, 0.44), (0.0, 0.46)], VERDIGRIS, segs=16,
              y0=y0 + 0.5)
    m.revolve(BRONZE, [(0.1, 0.0), (0.42, 0.18), (0.36, 0.26), (0.0, 0.28)], GILT, segs=16, y0=y0 + 0.92)
    mast_top = y0 + tall
    m.revolve(BRONZE, [(0.09, 0.0), (0.07, mast_top - y0 - 0.9), (0.0, mast_top - y0 - 0.9)], VERDIGRIS, segs=10,
              y0=y0 + 0.9)
    ring_lo, ring_hi = y0 + 1.4, y0 + 1.4 + tall * 0.5
    for k in range(9):
        y = ring_lo + (ring_hi - ring_lo) * k / 8
        m.torus(BRONZE, y, 0.38 - 0.012 * k, 0.07, VERDIGRIS if k % 2 else GILT, segs=10, sides=4)
    # Flame screen (suien): two crossed openwork plates, solid here.
    fy = ring_hi + 0.35
    for yaw in (0.0, math.pi / 2):
        m.box(BRONZE, (0, fy + 0.45, 0), (0.42, 0.45, 0.025), GILT, yaw=yaw, shade=0.9)
    m.revolve(BRONZE, [(0.0, 0.0), (0.2, 0.12), (0.2, 0.26), (0.0, 0.38)], GILT, segs=12, y0=fy + 1.0)
    m.revolve(BRONZE, [(0.0, 0.0), (0.24, 0.1), (0.25, 0.3), (0.14, 0.48), (0.0, 0.62)], GILT, segs=14,
              y0=fy + 1.42)


def pagoda(tiers):
    m = Model()
    podium(m)
    y = PODIUM_TOP
    body = 3.5
    for k in range(tiers):
        half = body * (1 - 0.12 * k)
        h = 3.2
        if k:
            balcony(m, y, half + 0.55)
        wall_top = walls(m, y, half, h, door_dark=k > 0)
        bracket_top = brackets(m, wall_top, half)
        eave_half = half + 1.8
        y_eave = bracket_top + 0.05
        y_top = y_eave + 1.25
        roof(m, y_eave, eave_half, y_top, half - 0.4)
        # The next storey stands on this roof.
        y = y_top + 0.12
    spire(m, y, 5.0)
    return m


def main():
    for tiers in (5, 3):
        m = pagoda(tiers)
        out = Path(f"assets/temple-pagoda-{tiers}.glb")
        data = m.glb(f"{tiers}-storey pagoda")
        out.write_bytes(data)
        print(f"{out}: {m.triangles()} triangles, {len(data)} bytes")


if __name__ == "__main__":
    main()
