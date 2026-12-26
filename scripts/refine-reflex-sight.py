#!/usr/bin/env python3
"""Slim the M4A1's reflex hood and clear its sight picture (#855, #856).

`assets/kit/rifle-coyote.glb` carried a reflex sight whose hood was 12 mm
thick at the sides and 11 mm over the top, and the front sight post with its
two protective ears stood in the window when aiming. This one-shot migration:

* thins the hood's walls and roof to half their thickness. The window, the
  glass and the base that clamps to the rail keep their size. Every surface
  above the base (hood, controls, edges and fittings) moves with the walls,
  so nothing floats or sinks through;
* lowers the front sight post and its ring into a low stump under the
  handguard's line, so the sight picture holds only the lit red dot that
  `kit.rs` draws on the sight line.

The script marks the file when it is done and refuses to run twice.

Run it once: python3 scripts/refine-reflex-sight.py
"""

import json
import math
import struct
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GLB = ROOT / "assets/kit/rifle-coyote.glb"
MARK = "reflex-sight-refined"

# The hood surfaces: hood, rubber controls, burnished edges, fittings.
HOOD_MESHES = ("Coyote tan reflex hood", "Matte rubber controls and gasket",
               "Burnished edge and recessed hardware", None)
HOOD_Z = (-0.375, -0.29)
# The window's half width and its top edge. Material outside these is wall
# and roof, and keeps `KEEP` of its thickness.
WINDOW_X = 0.0202
WINDOW_TOP = 0.0262
KEEP = 0.5
# The base below the window keeps its width; the walls narrow above it.
BASE_TOP = (-0.014, -0.006)

# The front sight: a stem on the gas block carrying the post and its ring,
# ahead of the hood. Everything above the stem's foot folds down to `FOLDED`,
# under the handguard's top (-0.034) and far below the window.
FRONT_SIGHT_Z = (-0.67, -0.65)
FRONT_SIGHT_HALF_WIDTH = 0.019
FRONT_SIGHT_FOOT = -0.064
FRONT_SIGHT_TOP = -0.0015
FOLDED = -0.042
FRONT_POST_MESH = "rifle_eac486"
BODY_MESH = "rifle_232528"


def smoothstep(a, b, v):
    t = min(max((v - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def view(gltf, blob, accessor_index, width):
    """The float or index data of an accessor, as an array plus its offset."""
    accessor = gltf["accessors"][accessor_index]
    buffer_view = gltf["bufferViews"][accessor["bufferView"]]
    offset = buffer_view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    stride = buffer_view.get("byteStride", 0)
    code = {5126: "f", 5123: "H", 5125: "I"}[accessor["componentType"]]
    item = array(code).itemsize
    if stride and stride != width * item:
        sys.exit(f"accessor {accessor_index} is interleaved")
    values = array(code)
    values.frombytes(bytes(blob[offset:offset + accessor["count"] * width * item]))
    return values, offset


def store(blob, values, offset):
    data = values.tobytes()
    blob[offset:offset + len(data)] = data


def hood(x, y, z):
    """Where a hood point goes, and the scale of the move along x and y."""
    if not HOOD_Z[0] <= z <= HOOD_Z[1]:
        return x, y, 1.0, 1.0
    sx = sy = 1.0
    if abs(x) > WINDOW_X:
        weight = smoothstep(*BASE_TOP, y)
        slim = WINDOW_X + (abs(x) - WINDOW_X) * KEEP
        x = math.copysign(abs(x) + (slim - abs(x)) * weight, x)
        sx = 1.0 + (KEEP - 1.0) * weight
    if y > WINDOW_TOP:
        y = WINDOW_TOP + (y - WINDOW_TOP) * KEEP
        sy = KEEP
    return x, y, sx, sy


def front_sight(x, y, z):
    """Where a front sight point goes, folded down under the handguard."""
    if not (FRONT_SIGHT_Z[0] <= z <= FRONT_SIGHT_Z[1] and abs(x) <= FRONT_SIGHT_HALF_WIDTH
            and y > FRONT_SIGHT_FOOT):
        return x, y, 1.0, 1.0
    squash = (FOLDED - FRONT_SIGHT_FOOT) / (FRONT_SIGHT_TOP - FRONT_SIGHT_FOOT)
    return x, FRONT_SIGHT_FOOT + (y - FRONT_SIGHT_FOOT) * squash, 1.0, squash


def reshape(gltf, blob, primitive, move):
    attributes = primitive["attributes"]
    positions, at = view(gltf, blob, attributes["POSITION"], 3)
    normals, normals_at = view(gltf, blob, attributes["NORMAL"], 3)
    tangents = None
    if "TANGENT" in attributes:
        tangents, tangents_at = view(gltf, blob, attributes["TANGENT"], 4)
    for i in range(len(positions) // 3):
        x, y, z = positions[3 * i:3 * i + 3]
        nx, ny, sx, sy = move(x, y, z)
        positions[3 * i] = nx
        positions[3 * i + 1] = ny
        # Normals follow the inverse transpose, tangents the map itself.
        n = (normals[3 * i] / sx, normals[3 * i + 1] / sy, normals[3 * i + 2])
        length = math.sqrt(sum(c * c for c in n)) or 1.0
        normals[3 * i:3 * i + 3] = array("f", (c / length for c in n))
        if tangents is not None:
            t = (tangents[4 * i] * sx, tangents[4 * i + 1] * sy, tangents[4 * i + 2])
            length = math.sqrt(sum(c * c for c in t)) or 1.0
            tangents[4 * i:4 * i + 3] = array("f", (c / length for c in t))
    store(blob, positions, at)
    store(blob, normals, normals_at)
    if tangents is not None:
        store(blob, tangents, tangents_at)
    bounds(gltf, attributes["POSITION"], positions)


def bounds(gltf, accessor_index, positions):
    accessor = gltf["accessors"][accessor_index]
    columns = [positions[c::3] for c in range(3)]
    accessor["min"] = [min(c) for c in columns]
    accessor["max"] = [max(c) for c in columns]


def main():
    data = GLB.read_bytes()
    magic, version, _ = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67 and version == 2
    json_length, json_type = struct.unpack_from("<II", data, 12)
    assert json_type == 0x4E4F534A
    gltf = json.loads(data[20:20 + json_length])
    bin_at = 20 + json_length
    bin_length, bin_type = struct.unpack_from("<II", data, bin_at)
    assert bin_type == 0x004E4942
    blob = bytearray(data[bin_at + 8:bin_at + 8 + bin_length])

    extras = gltf["asset"].setdefault("extras", {})
    if extras.get(MARK):
        sys.exit(f"{GLB.name} is already refined")

    meshes = {mesh.get("name"): mesh for mesh in gltf["meshes"]}
    for name in HOOD_MESHES:
        for primitive in meshes[name]["primitives"]:
            reshape(gltf, blob, primitive, hood)
    for name in (BODY_MESH, FRONT_POST_MESH):
        for primitive in meshes[name]["primitives"]:
            reshape(gltf, blob, primitive, front_sight)

    extras[MARK] = True
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    blob += b"\0" * (-len(blob) % 4)
    out = struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(blob))
    out += struct.pack("<II", len(text), 0x4E4F534A) + text
    out += struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)
    GLB.write_bytes(out)


if __name__ == "__main__":
    main()
