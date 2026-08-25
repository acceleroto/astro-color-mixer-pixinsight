"""Profile a bounded synthetic ACE render and print an IMX571 projection."""

from __future__ import annotations

import argparse
import gc
import time
import tracemalloc

import numpy as np

from ace_siril import AceEngine
from ace_siril.models import EffectParameters
from ace_siril.performance import (
    IMX571_HEIGHT,
    IMX571_WIDTH,
    estimate_memory_budget,
    format_bytes,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=256)
    parser.add_argument("--height", type=int, default=256)
    parser.add_argument("--texture", type=int, default=35)
    parser.add_argument("--clarity", type=int, default=20)
    parser.add_argument("--dehaze", type=int, default=0)
    args = parser.parse_args()
    rng = np.random.default_rng(0xACE598)
    source = rng.uniform(0.02, 0.70, (args.height, args.width, 3)).astype(np.float32)
    params = EffectParameters(
        texture=args.texture,
        clarity=args.clarity,
        dehaze=args.dehaze,
    )
    gc.collect()
    tracemalloc.start()
    started = time.perf_counter()
    result = AceEngine().render(source, params)
    elapsed = time.perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"scene: {args.width}x{args.height}")
    print(f"elapsed: {elapsed:.3f}s")
    print(f"tracemalloc peak: {format_bytes(peak)}")
    print(f"output finite: {bool(np.isfinite(result.rgb).all())}")
    report = estimate_memory_budget(IMX571_WIDTH, IMX571_HEIGHT)
    print(f"IMX571 projected peak: {format_bytes(report.estimated_peak_bytes)}")
    print(f"IMX571 budget status: {'within' if report.within_budget else 'over'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
