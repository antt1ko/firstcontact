#!/usr/bin/env python3
"""Give the Embassy playground's carousel its own node, so it can turn (#852).

The carousel's deck, centre post and handles were baked into the playground's
single "Garden court" mesh. This one-shot migration moves every triangle that
lies wholly inside the carousel's cylinder into a new mesh, centred on the
centre post, and hangs it on a new "Carousel" node at the post. The game then
turns that node about +Y as the map's spinner says.

No triangle straddles the cylinder's edge, so the split is clean.

Run it once on the earlier layout: python3 scripts/split-carousel.py
"""

import importlib.util
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("spin", ROOT / "scripts/spin-noughts-blocks.py")
spin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(spin)

NODE = "Carousel"
# The carousel's centre in the garden mesh's own space (its world x and z on
# the Embassy, where the garden node and the model's pose cancel out).
CENTRE = (11.82, -53.66)
RADIUS = 1.4
TOP = 1.3


def main():
    gltf, blob = spin.read_glb(spin.GLB)
    if any(node.get("name") == NODE for node in gltf["nodes"]):
        sys.exit("the carousel is already split; restore the earlier GLB to run again")
    meshes = [
        (mesh.get("name"), [spin.decode_primitive(gltf, blob, p) for p in mesh["primitives"]])
        for mesh in gltf["meshes"]
    ]
    garden_node = next(n for n in gltf["nodes"] if n.get("name") == "Garden court 1")
    garden = garden_node["mesh"]
    origin = garden_node.get("translation", [0.0, 0.0, 0.0])
    # The garden node sits at +53.46 in z and the model at -53.46, so a
    # vertex's world x and z are its own.
    shift = origin[2] - 53.46

    def inside(p):
        return math.hypot(p[0] - CENTRE[0], p[2] + shift - CENTRE[1]) < RADIUS and p[1] < TOP

    kept, moved = [], []
    straddling = 0
    for prim in meshes[garden][1]:
        positions = prim["attributes"]["POSITION"][1]
        stay, go = [], []
        for tri in prim["triangles"]:
            n = sum(inside(positions[v]) for v in tri)
            if n == 3:
                go.append(tri)
            else:
                straddling += n > 0
                stay.append(tri)
        if stay:
            kept.append(spin.subset(prim, stay))
        if go:
            moved.append((prim, go))
    if straddling or not moved:
        sys.exit(f"{straddling} triangles straddle the carousel's edge; {len(moved)} parts inside")
    # The post's centre, from the deck's extent, is the node's origin.
    points = [prim["attributes"]["POSITION"][1][v] for prim, tris in moved for tri in tris for v in tri]
    cx = (min(p[0] for p in points) + max(p[0] for p in points)) / 2
    cz = (min(p[2] for p in points) + max(p[2] for p in points)) / 2
    pivot = (cx, 0.0, cz)
    carousel = [
        spin.subset(prim, tris, lambda p, o=pivot: tuple(a - b for a, b in zip(p, o)))
        for prim, tris in moved
    ]
    meshes[garden] = (meshes[garden][0], kept)
    meshes.append((NODE, carousel))
    gltf["nodes"].append(
        {
            "name": NODE,
            "mesh": len(meshes) - 1,
            "translation": [round(origin[0] + cx, 6), round(origin[1], 6), round(origin[2] + cz, 6)],
        }
    )
    gltf["scenes"][0]["nodes"].append(len(gltf["nodes"]) - 1)
    spin.write_glb(spin.GLB, gltf, spin.encode(gltf, meshes))
    print(f"carousel: {sum(len(t) for _, t in moved)} triangles, post at x {cx:.4f}, z {cz + shift:.4f}")


if __name__ == "__main__":
    main()
