"""Color-space primitives shared by all ACE operations."""

from __future__ import annotations

import numpy as np

from .arrays import Float32Image, Float32Map, canonical_map, validate_rgb

LUMINANCE_COEFFICIENTS = np.asarray((0.2126, 0.7152, 0.0722), dtype=np.float32)
EPSILON = 1.0e-6
MIN_RECONSTRUCTION_RATIO = 0.45
MAX_RECONSTRUCTION_RATIO = 2.20


def luminance_from_rgb(rgb: Float32Image) -> Float32Map:
    """Return ACE's Rec. 709-style luminance field."""

    source = validate_rgb(rgb)
    return np.asarray(
        np.tensordot(source, LUMINANCE_COEFFICIENTS, axes=([-1], [0])), dtype=np.float32
    )


def saturation_from_rgb(rgb: Float32Image) -> Float32Map:
    """Return the source saturation proxy used by compact-source guards."""

    source = validate_rgb(rgb)
    maximum = np.max(source, axis=-1)
    minimum = np.min(source, axis=-1)
    return np.divide(
        maximum - minimum,
        maximum,
        out=np.zeros_like(maximum, dtype=np.float32),
        where=maximum > EPSILON,
    ).astype(np.float32, copy=False)


def recombine_luminance(
    rgb: Float32Image,
    target_luminance: Float32Map,
    *,
    source_luminance: Float32Map | None = None,
) -> Float32Image:
    """Preserve source chroma while applying a bounded luminance target."""

    source = validate_rgb(rgb)
    height, width, _ = source.shape
    target = canonical_map(target_luminance, height=height, width=width)
    current = (
        luminance_from_rgb(source)
        if source_luminance is None
        else canonical_map(source_luminance, height=height, width=width)
    )
    bounded_target = np.clip(target, 0.0, 1.0)
    ratio = np.divide(
        bounded_target,
        np.maximum(current, EPSILON),
        out=np.full_like(bounded_target, MAX_RECONSTRUCTION_RATIO),
        where=current > EPSILON,
    )
    ratio = np.clip(ratio, MIN_RECONSTRUCTION_RATIO, MAX_RECONSTRUCTION_RATIO)
    return np.clip(source * ratio[..., None], 0.0, 1.0).astype(np.float32)


def apply_luminance_delta(
    rgb: Float32Image,
    delta: Float32Map,
    *,
    source_luminance: Float32Map | None = None,
) -> Float32Image:
    """Apply a signed luminance delta using ACE's RGB reconstruction."""

    source = validate_rgb(rgb)
    current = (
        luminance_from_rgb(source)
        if source_luminance is None
        else canonical_map(
            source_luminance, height=source.shape[0], width=source.shape[1]
        )
    )
    change = canonical_map(delta, height=source.shape[0], width=source.shape[1])
    return recombine_luminance(
        source, np.clip(current + change, 0.0, 1.0), source_luminance=current
    )


__all__ = [
    "EPSILON",
    "LUMINANCE_COEFFICIENTS",
    "MAX_RECONSTRUCTION_RATIO",
    "MIN_RECONSTRUCTION_RATIO",
    "apply_luminance_delta",
    "luminance_from_rgb",
    "recombine_luminance",
    "saturation_from_rgb",
]
