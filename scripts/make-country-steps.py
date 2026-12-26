#!/usr/bin/env python3
"""Original procedural boot sounds for shallow water. Wood uses separate Foley takes.

Run with no argument for the wading steps, or with `plunge` for the jump
landings (#844).
"""

import math
import random
import runpy
from pathlib import Path

audio = runpy.run_path(str(Path(__file__).with_name("make-weather-sounds.py")))
RATE = audio["RATE"]


def step(rng):
    samples = [0.0] * int(RATE * 0.46)
    noise = [rng.uniform(-1, 1) for _ in samples]
    low = audio["lowpass"](noise, 650)
    high = audio["highpass"](noise, 2600)
    pitch = rng.uniform(0.9, 1.1)
    for i, rumble in enumerate(low):
        t = i / RATE
        heel = min(t * 500, 1) * math.exp(-30 * t)
        samples[i] = heel * (1.35 * rumble + 0.09 * math.sin(math.tau * 94 * pitch * t))
        samples[i] += 0.21 * high[i] * min(38 * t, 1) * math.exp(-15 * t)
    # Closely spaced air bubbles with a sparser tail of falling droplets.
    for _ in range(150):
        start = int(RATE * (0.008 + 0.29 * rng.random() ** 3))
        f = rng.uniform(440, 4200)
        gain = rng.uniform(0.008, 0.046) * math.exp(-6 * start / RATE)
        for i in range(int(RATE * 0.04)):
            t = i / RATE
            samples[start + i] += gain * math.exp(-165 * t) * math.sin(
                math.tau * f * t * (1 + 4 * t)
            )
    return samples


def plunge(rng):
    """Landing from a jump into knee-deep water (#844): the slap of boots
    breaking the surface, the dull whump of the water pushed aside, the
    rising "bloop" of the air pocket closing, a hiss of spray, then bubbles
    and droplets falling back."""
    n = int(RATE * 1.15)
    samples = [0.0] * n
    noise = [rng.uniform(-1, 1) for _ in range(n)]
    low = audio["lowpass"](noise, 320)
    mid = audio["highpass"](audio["lowpass"](noise, 4200), 380)
    spray = audio["highpass"](noise, 2800)
    for i in range(n):
        t = i / RATE
        slap = min(t * 900, 1) * math.exp(-55 * t)
        whump = min(t * 120, 1) * math.exp(-8.5 * t)
        hiss = min(t * 14, 1) * math.exp(-4.2 * t)
        samples[i] = 1.1 * slap * mid[i] + 1.7 * whump * low[i] + 0.3 * hiss * spray[i]
    # The air pocket behind the legs closes with a rising, ringing bloop.
    for start_s, f0, f1, gain in ((0.075, 170, 520, 0.42), (0.13, 260, 760, 0.22)):
        start = int(RATE * (start_s + rng.uniform(-0.01, 0.01)))
        phase = 0.0
        for i in range(int(RATE * 0.12)):
            t = i / RATE
            f = f0 + (f1 - f0) * min(t / 0.07, 1)
            phase += math.tau * f / RATE
            samples[start + i] += gain * min(t * 400, 1) * math.exp(-28 * t) * math.sin(phase)
    # Bubbles rising through the churned water, then droplets landing back.
    for _ in range(260):
        start = int(RATE * (0.03 + 0.55 * rng.random() ** 1.6))
        f = rng.uniform(380, 3400)
        gain = rng.uniform(0.01, 0.05) * math.exp(-3.2 * start / RATE)
        for i in range(int(RATE * 0.045)):
            t = i / RATE
            samples[start + i] += gain * math.exp(-140 * t) * math.sin(math.tau * f * t * (1 + 5 * t))
    for _ in range(70):
        start = int(RATE * rng.uniform(0.28, 1.0))
        f = rng.uniform(1400, 5200)
        gain = rng.uniform(0.008, 0.035)
        for i in range(int(RATE * 0.03)):
            if start + i >= n:
                break
            t = i / RATE
            samples[start + i] += gain * math.exp(-190 * t) * math.sin(math.tau * f * t * (1 + 8 * t))
    fade = int(RATE * 0.12)
    for i in range(fade):
        samples[n - fade + i] *= 1 - i / fade
    return samples


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["plunge"]:
        rng = random.Random(844)
        for i in range(2):
            audio["write"](f"plunge{i}.ogg", plunge(rng), 0.8)
    else:
        rng = random.Random(701)
        for i in range(4):
            audio["write"](f"splash{i}.ogg", step(rng), 0.69)
