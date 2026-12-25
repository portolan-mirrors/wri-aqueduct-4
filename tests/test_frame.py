#!/usr/bin/env python3
"""The thumbnail frame: world-width frames stay 3:2, tall ones keep their data.

tools/thumbnail.py's frame() trims the height of a frame clamped to the
world's width back to 3:2, and leaves a frame that max_context kept short
of 3:2 alone, so a tall collection is never cropped.

No network, no chiitiler. Run: python3 tests/test_frame.py
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("thumbnail", ROOT / "tools" / "thumbnail.py")
thumb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(thumb)


def aspect(b):
    w, s, e, n = b
    return (thumb.mx(e) - thumb.mx(w)) / (thumb.my(n) - thumb.my(s))


failed = []
world = thumb.frame(-180, -60, 180, 84)
if abs(aspect(world) - 1.5) > 1e-6:
    failed.append(f"world frame is {aspect(world):.3f}:1, not 3:2")
if abs(world[0] + 180) > 1e-6 or abs(world[2] - 180) > 1e-6:
    failed.append(f"world frame does not span every longitude: {world}")

# Great Britain: tall in Web Mercator, so max_context caps the padding.
tall_in = (-7.5, 49.9, 1.8, 60.8)
tall = thumb.frame(*tall_in)
if tall[1] > tall_in[1] or tall[3] < tall_in[3]:
    failed.append(f"tall frame {tall} crops the bbox {tall_in}")

if failed:
    print("\n".join("FAIL: " + f for f in failed))
    sys.exit(1)
print("OK: world frames are 3:2 and tall frames keep their bbox")
