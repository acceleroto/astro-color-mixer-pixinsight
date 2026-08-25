"""Small deterministic astronomical scenes usable by tools and tests."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

Float32Image = NDArray[np.float32]


def gradient_scene(height: int = 48, width: int = 64) -> Float32Image:
    """Return a smooth RGB gradient with a compact bright source."""

    y = np.linspace(0.035, 0.62, height, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
    red = np.broadcast_to(0.06 + 0.55 * y + 0.05 * x, (height, width))
    green = np.broadcast_to(0.08 + 0.48 * y + 0.025 * x, (height, width))
    blue = np.broadcast_to(0.12 + 0.38 * y, (height, width))
    yy, xx = np.mgrid[:height, :width]
    star = np.exp(-((xx - width * 0.68) ** 2 + (yy - height * 0.36) ** 2) / 18.0)
    rgb = np.stack(
        (
            red + 0.24 * star,
            green + 0.20 * star,
            blue + 0.17 * star,
        ),
        axis=-1,
    )
    return np.clip(rgb, 0.0, 1.0).astype(np.float32)


def noisy_scene(height: int = 32, width: int = 40) -> Float32Image:
    """Return a seeded textured scene for property-style range checks."""

    rng = np.random.default_rng(0xACE598)
    base = gradient_scene(height, width)
    noise = rng.normal(0.0, 0.012, size=base.shape).astype(np.float32)
    return np.clip(base + noise, 0.0, 1.0).astype(np.float32)


def constant_scene(
    value: float = 0.25, height: int = 16, width: int = 20
) -> Float32Image:
    """Return an exact constant RGB image."""

    return np.full((height, width, 3), value, dtype=np.float32)


__all__ = ["constant_scene", "gradient_scene", "noisy_scene"]
