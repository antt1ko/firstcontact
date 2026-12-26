#!/usr/bin/env python3
"""Make the Embassy playground's noughts-and-crosses blocks and carousel spin (#851, #852).

Adds a spinner to the Embassy map for each of the 18 blocks, turning on its
horizontal axle, and one for the carousel, turning about its centre post.
Every pivot comes from the playground model's node of the same name, placed
where the map puts the model, so the map and the drawing cannot disagree.

It finds everything by name and replaces only its own spinners, so it can be
run again after a rebase: python3 scripts/add-embassy-spinners.py
"""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("spin", ROOT / "scripts/spin-noughts-blocks.py")
spin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(spin)

MAP = ROOT / "assets/maps/embassy.map.json"
# A block is 0.228 x 0.362 x 0.376 m of wood on a steel axle. Its moment of
# inertia is light enough that a rifle round clipping its edge whirls it.
BLOCK = {"axis": [0.0, 0.0, 1.0], "reach": 0.05, "length": 0.38, "solid": "wood", "inertia": 0.05, "friction": 3.0}
# The carousel is heavy and its bearing stiff, so a round only nudges it.
CAROUSEL = {"axis": [0.0, 1.0, 0.0], "reach": 1.3, "length": 2.0, "solid": "metal", "inertia": 6.0, "friction": 0.25}
CAROUSEL_HEIGHT = 0.5


def main():
    gltf, _ = spin.read_glb(spin.GLB)
    data = json.loads(MAP.read_text())
    model = next(m for m in data["models"] if m["name"] == "playground")
    assert model.get("rot", [0, 0, 0, 1]) == [0.0, 0.0, 0.0, 1.0], "the playground model is turned"
    assert model.get("scale", [1, 1, 1]) == [1.0, 1.0, 1.0], "the playground model is scaled"

    def world(node):
        return [round(a + b, 6) for a, b in zip(node["translation"], model["pos"])]

    spinners = []
    for node in gltf["nodes"]:
        name = node.get("name", "")
        if name.startswith("Noughts and crosses") and " block " in name:
            spinners.append({"node": name, "pivot": world(node), **BLOCK})
        elif name == "Carousel":
            pivot = world(node)
            pivot[1] = CAROUSEL_HEIGHT
            spinners.append({"node": name, "pivot": pivot, **CAROUSEL})
    assert len(spinners) == 19, f"found {len(spinners)} spinners; run split-carousel.py first?"
    ours = {s["node"] for s in spinners}
    kept = [s for s in data.get("spinners", []) if s["node"] not in ours]
    data["spinners"] = kept + spinners
    MAP.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"{len(spinners)} spinners")


if __name__ == "__main__":
    main()
