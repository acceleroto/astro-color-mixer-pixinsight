"""Protected Clarity response families and final luminance deltas."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
from numpy.typing import ArrayLike

from ..models import (
    CLARITY_MODE_CLASSIC,
    CLARITY_MODE_DEFAULT,
    CLARITY_MODE_DUALZONE_30,
    CLARITY_MODE_DUALZONE_50,
    CLARITY_MODE_DUALZONE_BOOST,
    CLARITY_MODE_DUALZONE_DUST,
    CLARITY_MODE_DUALZONE_OPT,
    CLARITY_MODE_FEATUREFIT,
    CLARITY_MODE_FEATUREFIT_TWO_TERM,
    CLARITY_MODE_PRODUCT_PUNCH,
    CLARITY_MODE_V2,
    CLARITY_MODE_V2_DEPTH,
    CLARITY_MODE_V3_FULL,
    CLARITY_MODE_V4,
    AdvancedParameters,
)
from .arrays import Float32Map
from .filters import (
    clarity_dual_zone_blur,
    smooth_step,
)

CLARITY_AMOUNT = 1.20
CLARITY_BANDPASS_SOFT_LIMIT = 0.094
CLARITY_DARK_TROUGH_BALANCE = 0.38
CLARITY_DARK_TROUGH_MAX_DELTA = 0.018
CLARITY_FAINT_RIDGE_LIFT = 0.60
CLARITY_FAINT_RIDGE_MAX_DELTA = 0.012
CLARITY_FAINT_MID_POSITIVE_EXPANSION = 0.82


def _map(cache: Mapping[str, Float32Map], key: str, fallback: Float32Map) -> Float32Map:
    value = cache.get(key)
    return fallback if value is None else value


def clarity_classic_high_pass(
    luminance: ArrayLike,
    slider: float,
    advanced: AdvancedParameters,
    *,
    star_allowed: ArrayLike | None = None,
    protect_sky: bool = True,
) -> Float32Map:
    source = np.asarray(luminance, dtype=np.float32)
    radius = max(2, round(10 * advanced.factor("clarity_scale")))
    blur = clarity_dual_zone_blur(source, radius)
    normalized = np.clip(float(slider) / 100.0, -1.5, 1.5)
    fill = normalized * (1.55 if normalized >= 0 else 0.75)
    keep = np.ones_like(source)
    if protect_sky:
        highlight_keep = 0.62 + 0.38 * np.power(
            np.clip((1.03 - source) / 0.24, 0.0, 1.0), 0.65
        )
        keep *= highlight_keep
    if star_allowed is not None:
        stars = np.asarray(star_allowed, dtype=np.float32)
        keep *= np.power(0.28 + 0.72 * np.clip(stars, 0.0, 1.0), 0.90)
    return np.clip(
        2.0 * fill * np.clip(source - blur, -0.340, 0.340) * keep, -0.34, 0.34
    ).astype(np.float32)


def _response_profile(
    response: str, slider: float
) -> tuple[float, float, float, float, float]:
    high_t = (
        float(smooth_step(90, 150, max(0.0, slider)))
        if response == "light"
        else float(smooth_step(45, 125, max(0.0, slider)))
        if response == "strong"
        else float(smooth_step(75, 150, max(0.0, slider)))
    )
    if response == "light":
        return high_t, 0.88, 0.92, 1.08, 1.08
    if response == "strong":
        return high_t, 1.14, 1.16, 0.92, 0.95
    return high_t, 1.0, 1.0, 1.0, 1.0


def _weighted_blur_mean(
    field: Float32Map, weight: Float32Map, radius: int
) -> Float32Map:
    numerator = clarity_dual_zone_blur(field * weight, radius)
    denominator = clarity_dual_zone_blur(weight, radius)
    return (numerator / np.maximum(1.0e-5, denominator)).astype(np.float32)


def clarity_dual_zone(
    cache: Mapping[str, Float32Map],
    slider: float,
    advanced: AdvancedParameters,
    *,
    star_allowed: ArrayLike | None = None,
    protect_sky: bool = True,
    mode: str = CLARITY_MODE_DEFAULT,
) -> Float32Map:
    """Implement the active ACE dual-zone Clarity correction."""

    luminance = cache["luminance"]
    saturation = _map(cache, "source_saturation", np.zeros_like(luminance))
    activity = _map(cache, "clarity_activity", cache.get("clarity_layer", luminance))
    stars = (
        np.ones_like(luminance)
        if star_allowed is None
        else np.asarray(star_allowed, dtype=np.float32)
    )
    response = advanced.clarity_response
    high_t, mid_scale, dark_scale, bright_suppress_scale, saturation_suppress_scale = (
        _response_profile(response, slider)
    )
    if mode == CLARITY_MODE_DUALZONE_30:
        mid_scale *= 1.0 + 0.30 * high_t
        dark_scale *= 1.0 + 0.30 * high_t
    elif mode == CLARITY_MODE_DUALZONE_DUST:
        mid_scale *= 1.0 + 0.10 * high_t
        dark_scale *= 1.0 + 0.45 * high_t
        saturation_suppress_scale = 1.20
    elif mode == CLARITY_MODE_DUALZONE_50:
        mid_scale *= 1.0 + 0.50 * high_t
        dark_scale *= 1.0 + 0.50 * high_t
    if mode == CLARITY_MODE_DUALZONE_OPT:
        mid_gain, dark_gain, bright_gain = 3.54, 4.00, 1.91
        high_luma_suppression, high_sat_suppression = 0.53, 0.23
    else:
        mid_gain, dark_gain, bright_gain = 4.1064, 4.96, 1.91
        high_luma_suppression, high_sat_suppression = 0.60, 0.31
    mid_gain *= mid_scale
    dark_gain *= dark_scale
    value_scale = max(0.0, min(1.5, float(slider) / 100.0)) ** 0.82 * 1.32
    small = clarity_dual_zone_blur(luminance, 2)
    mid = clarity_dual_zone_blur(luminance, 8)
    large = clarity_dual_zone_blur(luminance, 28)
    local_base = clarity_dual_zone_blur(luminance, 56)
    band_mid = small - large
    band_dust = mid - large
    bright = np.maximum(
        np.asarray(smooth_step(0.56, 0.88, luminance), dtype=np.float32)
        * np.asarray(smooth_step(0.12, 0.36, saturation), dtype=np.float32),
        np.asarray(smooth_step(0.72, 0.96, luminance), dtype=np.float32)
        * np.asarray(smooth_step(0.004, 0.025, np.abs(activity)), dtype=np.float32),
    )
    activity_gate = np.asarray(
        smooth_step(
            0.0035
            if response == "balanced"
            else 0.005
            if response == "light"
            else 0.0024,
            0.022
            if response == "balanced"
            else 0.026
            if response == "light"
            else 0.017,
            np.abs(activity),
        ),
        dtype=np.float32,
    )
    star_power = np.power(np.clip(stars, 0.0, 1.0), 1.20)
    high_luma = np.asarray(smooth_step(0.56, 0.90, luminance), dtype=np.float32)
    high_sat = np.asarray(smooth_step(0.13, 0.40, saturation), dtype=np.float32)
    bright_restraint = bright if protect_sky else np.zeros_like(bright)
    high_tone_keep = (
        1.0 - 0.72 * np.asarray(smooth_step(0.72, 0.96, luminance), dtype=np.float32)
        if protect_sky
        else np.ones_like(luminance)
    )
    midtone_weight = (
        np.asarray(smooth_step(0.055, 0.20, luminance), dtype=np.float32)
        * high_tone_keep
        * activity_gate
        * star_power
        * (1.0 - 0.76 * bright_restraint)
    )
    dark_side = np.asarray(
        smooth_step(0.004, 0.060, np.maximum(local_base - luminance, 0.0)),
        dtype=np.float32,
    )
    dark_weight = (
        dark_side * activity_gate * star_power * (1.0 - 0.82 * bright_restraint)
    )
    bright_weight = np.asarray(np.clip(bright, 0.0, 1.0), dtype=np.float32)
    bright_weight = np.asarray(
        clarity_dual_zone_blur(bright_weight, 4), dtype=np.float32
    )
    midtone_weight = np.asarray(
        clarity_dual_zone_blur(np.clip(midtone_weight, 0.0, 1.0), 2),
        dtype=np.float32,
    )
    dark_weight = np.asarray(
        clarity_dual_zone_blur(np.clip(dark_weight, 0.0, 1.0), 2),
        dtype=np.float32,
    )
    bright_risk = np.clip(bright_weight + 0.55 * high_luma * high_sat, 0.0, 1.0)
    raw_bright = 0.076 * value_scale * band_mid * bright_gain
    raw_mid = 0.070 * value_scale * band_mid
    raw_dark = (
        -0.050 * value_scale * np.maximum(-(luminance - local_base), 0.0)
        + 0.040 * value_scale * band_dust
    )
    bright_mean = _weighted_blur_mean(raw_bright, bright_weight, 18)
    mid_mean = clarity_dual_zone_blur(raw_mid, 26)
    dark_mean = clarity_dual_zone_blur(raw_dark, 22)
    bright_delta = np.clip(raw_bright - bright_mean, -0.030, 0.023) * bright_weight
    mid_delta = (raw_mid - mid_mean) * midtone_weight * mid_gain
    dark_delta = (
        (raw_dark - dark_mean) * dark_weight * dark_gain * CLARITY_DARK_TROUGH_BALANCE
    )
    shadow_room = np.asarray(smooth_step(0.040, 0.22, luminance), dtype=np.float32)
    dark_delta = np.where(
        dark_delta < 0,
        np.maximum(-CLARITY_DARK_TROUGH_MAX_DELTA, dark_delta * shadow_room),
        dark_delta,
    )
    correction = bright_delta + mid_delta + dark_delta
    faint_midtone = np.asarray(
        smooth_step(0.018, 0.11, luminance), dtype=np.float32
    ) * (1.0 - np.asarray(smooth_step(0.40, 0.62, luminance), dtype=np.float32))
    structured = np.maximum(midtone_weight, 0.58 * dark_weight)
    peak_guard = np.asarray(smooth_step(0.32, 0.58, luminance), dtype=np.float32)
    plateau_safe = np.clip(
        1.0 - (1.15 * high_luma + 1.05 * high_sat + bright_risk + 0.80 * peak_guard),
        0.0,
        1.0,
    )
    ridge_signal = np.maximum(0.0, luminance - local_base)
    ridge_activity = np.asarray(
        smooth_step(0.0015, 0.012, np.abs(band_mid) + 0.65 * np.abs(band_dust)),
        dtype=np.float32,
    )
    ridge_lift = np.minimum(
        CLARITY_FAINT_RIDGE_MAX_DELTA,
        CLARITY_FAINT_RIDGE_LIFT
        * value_scale
        * ridge_signal
        * faint_midtone
        * ridge_activity
        * structured
        * plateau_safe,
    )
    correction += ridge_lift
    correction = np.where(
        correction > 0,
        correction
        * (
            1.0
            + CLARITY_FAINT_MID_POSITIVE_EXPANSION
            * faint_midtone
            * structured
            * plateau_safe
        ),
        correction,
    )
    suppression = (
        high_luma_suppression * high_luma
        + high_sat_suppression * saturation_suppress_scale * high_sat
        if protect_sky
        else 0.0
    )
    positive_t = np.asarray(
        smooth_step(0.001, 0.019, np.maximum(correction, 0)), dtype=np.float32
    )
    correction = np.where(
        correction > 0,
        correction
        * np.clip(
            1.0
            - (0.82 / max(0.5, 1.0))
            * suppression
            * positive_t
            * positive_t
            * (3 - 2 * positive_t),
            0.0,
            1.0,
        ),
        correction,
    )
    return np.clip(correction, -0.070, 0.052).astype(np.float32)


def clarity_v4(
    cache: Mapping[str, Float32Map],
    slider: float,
    advanced: AdvancedParameters,
    *,
    star_allowed: ArrayLike | None = None,
    protect_sky: bool = True,
) -> Float32Map:
    luminance = cache["luminance"]
    relief = _map(cache, "clarity_relief", cache.get("clarity_layer", luminance))
    activity = _map(cache, "clarity_activity", np.abs(relief))
    stars = (
        np.ones_like(luminance)
        if star_allowed is None
        else np.asarray(star_allowed, dtype=np.float32)
    )
    value = np.clip(float(slider) / 100.0, -1.5, 1.5)
    midtone = np.asarray(
        smooth_step(0.05, 0.165, luminance)
        * (1.0 - np.asarray(smooth_step(0.65, 0.925, luminance), dtype=np.float32)),
        dtype=np.float32,
    )
    activity_weight = np.asarray(
        smooth_step(0.0035, 0.022, np.abs(activity)), dtype=np.float32
    )
    keep = midtone * activity_weight * np.power(np.clip(stars, 0, 1), 1.0)
    if protect_sky:
        keep *= 1.0 - 0.86 * np.asarray(
            smooth_step(0.70, 0.965, luminance), dtype=np.float32
        )
    result = value * 2.15 * relief * keep
    return np.clip(result, -0.095, 0.090).astype(np.float32)


def compute_clarity_delta(
    cache: Mapping[str, Float32Map],
    slider: float,
    mode: str,
    advanced: AdvancedParameters,
    *,
    star_allowed: ArrayLike | None = None,
    protect_sky: bool = True,
    prevent_dark: bool = True,
) -> Float32Map:
    """Dispatch the active source-confirmed Clarity family."""

    if slider == 0:
        return np.zeros_like(cache["luminance"])
    if mode == CLARITY_MODE_CLASSIC:
        return clarity_classic_high_pass(
            cache["luminance"],
            slider,
            advanced,
            star_allowed=star_allowed,
            protect_sky=protect_sky,
        )
    if mode == CLARITY_MODE_V4:
        return clarity_v4(
            cache, slider, advanced, star_allowed=star_allowed, protect_sky=protect_sky
        )
    if (
        mode
        in {
            CLARITY_MODE_DUALZONE_OPT,
            CLARITY_MODE_DUALZONE_BOOST,
            CLARITY_MODE_DUALZONE_30,
            CLARITY_MODE_DUALZONE_DUST,
            CLARITY_MODE_DUALZONE_50,
            CLARITY_MODE_DEFAULT,
        }
        and slider > 0
    ):
        return clarity_dual_zone(
            cache,
            slider,
            advanced,
            star_allowed=star_allowed,
            protect_sky=protect_sky,
            mode=mode,
        )
    if mode == CLARITY_MODE_PRODUCT_PUNCH and slider > 0:
        base = clarity_dual_zone(
            cache,
            slider,
            advanced,
            star_allowed=star_allowed,
            protect_sky=protect_sky,
            mode=CLARITY_MODE_DUALZONE_50,
        )
        classic = clarity_classic_high_pass(
            cache["luminance"],
            slider,
            advanced,
            star_allowed=star_allowed,
            protect_sky=protect_sky,
        )
        low_punch = 1.0 - float(smooth_step(42, 95, slider))
        dark_ramp = float(smooth_step(28, 82, slider))
        return np.clip(
            base
            + np.where(
                classic >= 0,
                classic * (0.19 + 0.17 * low_punch),
                classic * (0.040 + 0.075 * dark_ramp),
            ),
            -0.062,
            0.066,
        ).astype(np.float32)
    if mode in {
        CLARITY_MODE_V2,
        CLARITY_MODE_V2_DEPTH,
        CLARITY_MODE_V3_FULL,
        CLARITY_MODE_FEATUREFIT,
        CLARITY_MODE_FEATUREFIT_TWO_TERM,
    }:
        base = clarity_v4(
            cache,
            slider,
            advanced,
            star_allowed=star_allowed,
            protect_sky=protect_sky,
        )
        if mode == CLARITY_MODE_V2_DEPTH:
            floor = _map(cache, "local_floor", cache["luminance"])
            base += (
                -0.52
                * np.maximum(
                    0.0, cache["luminance"] - _map(cache, "clarity_local_base", floor)
                )
                * (
                    0.52
                    * np.asarray(
                        smooth_step(0.045, 0.18, cache["luminance"]), dtype=np.float32
                    )
                )
            )
        return np.clip(base, -0.105, 0.080).astype(np.float32)
    result = clarity_v4(
        cache, slider, advanced, star_allowed=star_allowed, protect_sky=protect_sky
    )
    if prevent_dark:
        floor = _map(cache, "local_floor", cache["luminance"])
        candidate = cache["luminance"] + result
        result = np.where(candidate < floor - 0.008, result * 0.65, result)
    return result.astype(np.float32)


__all__ = [
    "CLARITY_AMOUNT",
    "clarity_classic_high_pass",
    "clarity_dual_zone",
    "clarity_v4",
    "compute_clarity_delta",
]
