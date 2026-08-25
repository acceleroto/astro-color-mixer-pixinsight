"""Headless ACE processing engine and ordered recipe replay."""

from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import ArrayLike

from ..models import (
    CLARITY_MODE_CLASSIC,
    CLARITY_MODE_DEFAULT,
    CLARITY_MODE_V2_DEPTH,
    AdvancedParameters,
    EffectParameters,
    LassoGeometry,
    LassoPoint,
    ProcessingRecipe,
    ProtectionParameters,
    SourceSnapshot,
)
from .arrays import Float32Image, Float32Map, validate_rgb
from .clarity import compute_clarity_delta
from .color import (
    apply_luminance_delta,
    luminance_from_rgb,
    saturation_from_rgb,
)
from .dehaze import (
    DehazeFields,
    apply_negative_haze,
    build_veil_fields,
    compute_dehaze_delta,
)
from .filters import box_blur, smooth_step
from .lasso import build_full_resolution_lasso_weight_map
from .protection import (
    StarProtectionMaps,
    build_background_protection,
    build_star_protection,
    empty_star_protection,
)
from .resampling import downsample_rgb_antialias
from .texture import (
    TEXTURE_AMOUNT,
    TextureLayers,
    build_texture_layers,
    texture_coherent_open,
    texture_layer_for_mode,
    texture_strength_multiplier,
)


class CancellationLike(Protocol):
    def raise_if_cancelled(self) -> None: ...


class ProcessingCancelled(RuntimeError):
    """Raised when the caller cancels a preview or final render."""


@dataclass(frozen=True)
class LayerCache:
    """Disposable numerical maps derived from one RGB buffer and parameters."""

    width: int
    height: int
    luminance: Float32Map
    source_saturation: Float32Map
    texture: TextureLayers
    clarity_layer: Float32Map
    clarity_relief: Float32Map
    clarity_activity: Float32Map
    clarity_local_base: Float32Map
    dehaze_layer: Float32Map
    local_floor: Float32Map
    structure_confidence: Float32Map
    allowed_weight: Float32Map
    dehaze_fields: DehazeFields | None = None

    def with_dehaze_fields(self, fields: DehazeFields) -> LayerCache:
        return LayerCache(
            width=self.width,
            height=self.height,
            luminance=self.luminance,
            source_saturation=self.source_saturation,
            texture=self.texture,
            clarity_layer=self.clarity_layer,
            clarity_relief=self.clarity_relief,
            clarity_activity=self.clarity_activity,
            clarity_local_base=self.clarity_local_base,
            dehaze_layer=self.dehaze_layer,
            local_floor=self.local_floor,
            structure_confidence=self.structure_confidence,
            allowed_weight=self.allowed_weight,
            dehaze_fields=fields,
        )

    def as_mapping(self) -> Mapping[str, Float32Map]:
        return {
            "luminance": self.luminance,
            "source_saturation": self.source_saturation,
            "clarity_layer": self.clarity_layer,
            "clarity_relief": self.clarity_relief,
            "clarity_activity": self.clarity_activity,
            "clarity_local_base": self.clarity_local_base,
            "dehaze_layer": self.dehaze_layer,
            "local_floor": self.local_floor,
            "structure_confidence": self.structure_confidence,
            "allowed_weight": self.allowed_weight,
        }


def _empty_layer_cache(height: int, width: int) -> LayerCache:
    zeros = np.zeros((height, width), dtype=np.float32)
    ones = np.ones((height, width), dtype=np.float32)
    texture = TextureLayers(
        primary=zeros,
        artifact_safe=zeros,
        isotropic_only=zeros,
        compact_bright_only=zeros,
        wide=zeros,
        dog=zeros,
        tensor=zeros,
        hybrid_conservative=zeros,
        hybrid_medium=zeros,
        hybrid_light=zeros,
        hybrid_high=zeros,
        confidence=ones,
        acceptance=ones,
        star_mask=zeros,
        grid_guard=zeros,
        grid_guard_weight=ones,
    )
    return LayerCache(
        width=width,
        height=height,
        luminance=zeros,
        source_saturation=zeros,
        texture=texture,
        clarity_layer=zeros,
        clarity_relief=zeros,
        clarity_activity=zeros,
        clarity_local_base=zeros,
        dehaze_layer=zeros,
        local_floor=zeros,
        structure_confidence=ones,
        allowed_weight=ones,
    )


@dataclass(frozen=True)
class RenderResult:
    """Render output plus diagnostics needed by preview and validation."""

    rgb: Float32Image
    luminance_delta: Float32Map
    allowed_weight: Float32Map
    texture_map: Float32Map
    clarity_map: Float32Map
    dehaze_map: Float32Map
    star_protection: StarProtectionMaps
    cache: LayerCache
    elapsed_ms: float


class CancellationToken:
    """Thread-safe enough cooperative token for worker callbacks."""

    def __init__(self) -> None:
        self._cancelled = False

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def cancel(self) -> None:
        self._cancelled = True

    def raise_if_cancelled(self) -> None:
        if self._cancelled:
            raise ProcessingCancelled("ACE processing cancelled")


def _check_cancel(token: CancellationLike | None) -> None:
    if token is not None:
        token.raise_if_cancelled()


def _scale_lasso_geometry(
    geometry: LassoGeometry,
    scale: float,
    *,
    origin_x: float = 0.0,
    origin_y: float = 0.0,
) -> LassoGeometry:
    return LassoGeometry(
        points=tuple(
            LassoPoint(
                (point.x - origin_x) * scale,
                (point.y - origin_y) * scale,
            )
            for point in geometry.points
        ),
        feather=geometry.feather * scale,
        inverted=geometry.inverted,
    )


class AceEngine:
    """CPU-authoritative source-guided ACE engine."""

    def build_layer_cache(
        self,
        rgb: ArrayLike,
        advanced: AdvancedParameters,
        *,
        sample_scale: float = 1.0,
        texture_mode: str = "texture_hybrid_light_fast_test",
        clarity_mode: str = CLARITY_MODE_DEFAULT,
        clarity_active: bool = True,
        build_star_mask: bool = True,
        cancellation: CancellationLike | None = None,
    ) -> LayerCache:
        source = validate_rgb(rgb)
        height, width, _ = source.shape
        _check_cancel(cancellation)
        luminance = luminance_from_rgb(source)
        saturation = saturation_from_rgb(source)
        _check_cancel(cancellation)
        texture = build_texture_layers(
            luminance,
            saturation,
            advanced,
            sample_scale=sample_scale,
            mode=texture_mode,
            fast=True,
            build_star_mask=build_star_mask,
            selected_only=True,
        )
        _check_cancel(cancellation)
        texture_radius = max(
            1, round(3 * advanced.factor("texture_scale") * sample_scale)
        )
        clarity_radius = max(
            texture_radius + max(1, round(2 * sample_scale)),
            round(12 * advanced.factor("clarity_scale") * sample_scale),
        )
        clarity_blur = box_blur(luminance, clarity_radius)
        clarity_layer = np.asarray(
            np.clip(
                (box_blur(luminance, texture_radius) - clarity_blur) * 1.22,
                -0.094,
                0.094,
            ),
            dtype=np.float32,
        )
        clarity_relief = np.zeros_like(luminance)
        clarity_activity = np.zeros_like(luminance)
        local_base = np.zeros_like(luminance)
        needs_clarity_aux = clarity_active and clarity_mode != CLARITY_MODE_CLASSIC
        if needs_clarity_aux:
            clarity_small = box_blur(luminance, max(4, round(texture_radius * 1.5)))
            clarity_broad = box_blur(
                luminance, max(clarity_radius + 4, round(clarity_radius * 3.2))
            )
            clarity_relief = (
                0.45 * (clarity_small - clarity_blur)
                + 0.75 * (clarity_blur - clarity_broad)
            ).astype(np.float32)
            clarity_activity = box_blur(
                np.abs(clarity_relief), max(2, round(clarity_radius * 0.65))
            )
        if clarity_active and clarity_mode == CLARITY_MODE_V2_DEPTH:
            local_base = box_blur(luminance, max(clarity_radius, 32))
        dehaze_radius = max(
            clarity_radius + max(1, round(2 * sample_scale)),
            round(88 * advanced.factor("dehaze_veil_size") * sample_scale),
        )
        dehaze_blur = box_blur(luminance, dehaze_radius)
        background_gate = np.asarray(
            smooth_step(0.04, 0.24, luminance), dtype=np.float32
        )
        dehaze_layer = ((luminance - dehaze_blur) * background_gate).astype(np.float32)
        structure_seed = np.maximum.reduce(
            (
                np.abs(texture.primary) * 1.10 + 0.012,
                np.abs(clarity_layer) * 1.50,
                np.abs(dehaze_layer) * 0.80,
            )
        )
        floor, confidence, allowed = build_background_protection(
            luminance, structure_seed, advanced
        )
        _check_cancel(cancellation)
        return LayerCache(
            width=width,
            height=height,
            luminance=luminance,
            source_saturation=saturation,
            texture=texture,
            clarity_layer=clarity_layer,
            clarity_relief=clarity_relief,
            clarity_activity=clarity_activity,
            clarity_local_base=local_base,
            dehaze_layer=dehaze_layer,
            local_floor=floor,
            structure_confidence=confidence,
            allowed_weight=allowed,
        )

    def build_star_maps(
        self,
        cache: LayerCache,
        advanced: AdvancedParameters,
        protection: ProtectionParameters,
        *,
        cancellation: CancellationLike | None = None,
    ) -> StarProtectionMaps:
        _check_cancel(cancellation)
        if not protection.stars_active:
            return empty_star_protection((cache.height, cache.width))
        return build_star_protection(
            cache.luminance,
            advanced,
            protect_stars=True,
            protect_halos=protection.protect_halos,
            fast=True,
        )

    def render(
        self,
        rgb: ArrayLike,
        params: EffectParameters,
        *,
        advanced: AdvancedParameters | None = None,
        protection: ProtectionParameters | None = None,
        cache: LayerCache | None = None,
        lasso_weight: ArrayLike | None = None,
        cancellation: CancellationLike | None = None,
        sample_scale: float = 1.0,
    ) -> RenderResult:
        """Render one effect set without mutating the caller's RGB array."""

        start = time.perf_counter()
        source = validate_rgb(rgb)
        advanced_value = advanced or AdvancedParameters()
        protection_value = protection or ProtectionParameters()
        if cache is not None and (
            cache.height != source.shape[0] or cache.width != source.shape[1]
        ):
            cache = None
        if not params.has_effect:
            height, width, _ = source.shape
            empty = empty_star_protection((height, width))
            if cache is None:
                cache = _empty_layer_cache(height, width)
            zeros = np.zeros((height, width), dtype=np.float32)
            return RenderResult(
                rgb=np.array(source, copy=True),
                luminance_delta=zeros,
                allowed_weight=np.ones_like(zeros),
                texture_map=cache.texture.primary,
                clarity_map=cache.clarity_layer,
                dehaze_map=cache.dehaze_layer,
                star_protection=empty,
                cache=cache,
                elapsed_ms=(time.perf_counter() - start) * 1000,
            )
        _check_cancel(cancellation)
        if cache is None:
            cache = self.build_layer_cache(
                source,
                advanced_value,
                texture_mode=params.texture_mode,
                clarity_mode=params.clarity_mode,
                clarity_active=params.clarity != 0,
                cancellation=cancellation,
                sample_scale=sample_scale,
            )
        height, width, _ = source.shape
        star_maps = self.build_star_maps(
            cache, advanced_value, protection_value, cancellation=cancellation
        )
        star_allowed = star_maps.allowed_weight
        local_weight = (
            np.ones((height, width), dtype=np.float32)
            if lasso_weight is None
            else np.asarray(lasso_weight, dtype=np.float32)
        )
        if local_weight.shape != (height, width):
            raise ValueError("lasso_weight must match the image dimensions")
        if np.min(local_weight) < 0 or np.max(local_weight) > 1:
            raise ValueError("lasso_weight must be normalized to [0, 1]")
        _check_cancel(cancellation)
        star_protection = np.clip(1.0 - star_allowed, 0.0, 1.0)
        star_t = np.asarray(smooth_step(0.34, 0.92, star_protection), dtype=np.float32)
        texture_star_allowed = np.clip(1.0 - 0.86 * star_t, 0.0, 1.0)
        texture_layer = texture_layer_for_mode(
            cache.texture, params.texture_mode, params.texture
        )
        texture_amount = np.clip(params.texture / 100.0, -1.5, 1.5) * TEXTURE_AMOUNT
        texture_delta = (
            texture_amount
            * texture_strength_multiplier(params.texture_mode)
            * texture_layer
            * texture_star_allowed
        )
        background = (
            cache.allowed_weight
            if protection_value.protect_sky
            else np.ones_like(cache.allowed_weight)
        )
        texture_keep = 0.30 + 0.70 * background
        texture_keep += (
            (1.0 - texture_keep)
            * 0.80
            * texture_coherent_open(cache.structure_confidence)
            * np.asarray(
                smooth_step(0.010, 0.060, np.abs(texture_layer)), dtype=np.float32
            )
        )
        texture_delta *= texture_keep
        clarity_delta = compute_clarity_delta(
            cache.as_mapping(),
            params.clarity,
            params.clarity_mode,
            advanced_value,
            star_allowed=star_allowed,
            protect_sky=protection_value.protect_sky,
            prevent_dark=protection_value.prevent_dark,
        )
        clarity_delta *= 0.35 + 0.65 * background
        _check_cancel(cancellation)
        dehaze_fields = cache.dehaze_fields
        if params.dehaze and dehaze_fields is None:
            dehaze_fields = build_veil_fields(
                cache.luminance,
                cache.local_floor,
                advanced_value,
                star_allowed=star_allowed,
                full_resolution=True,
            )
            cache = cache.with_dehaze_fields(dehaze_fields)
        dehaze_delta = (
            compute_dehaze_delta(
                cache.luminance,
                dehaze_fields,
                params.dehaze,
                advanced_value,
                star_allowed=star_allowed,
                background_allowed=background,
                protect_sky=protection_value.protect_sky,
                mode=params.dehaze_mode,
            )
            if params.dehaze and dehaze_fields is not None
            else np.zeros_like(cache.luminance)
        )
        total = texture_delta + clarity_delta + dehaze_delta
        total *= local_weight
        if protection_value.protect_sky:
            confidence = cache.structure_confidence
            negative_keep = (
                background * (1.0 - 0.35 * (1.0 - confidence)) * star_allowed
            )
            positive_keep = (
                background * (1.0 - 0.38 * (1.0 - confidence)) * star_allowed
            )
            total = np.where(total < 0, total * negative_keep, total * positive_keep)
        else:
            total *= star_allowed
        if protection_value.prevent_dark:
            floor_limit = cache.local_floor - 0.008
            candidate = cache.luminance + total
            total = np.where(
                candidate < floor_limit,
                total * (0.35 + 0.65 * cache.structure_confidence),
                total,
            )
        _check_cancel(cancellation)
        output = apply_luminance_delta(source, total, source_luminance=cache.luminance)
        if params.dehaze < 0 and dehaze_fields is not None:
            output = apply_negative_haze(
                output, cache.luminance, params.dehaze, advanced_value
            )
        elif params.dehaze > 0 and dehaze_fields is not None:
            output = self._restore_dehaze_color(
                output,
                cache.luminance,
                dehaze_fields,
                params,
                advanced_value,
                protection_value.protect_sky,
            )
        allowed = np.clip(background * star_allowed * local_weight, 0.0, 1.0).astype(
            np.float32
        )
        _check_cancel(cancellation)
        return RenderResult(
            rgb=output.astype(np.float32),
            luminance_delta=total.astype(np.float32),
            allowed_weight=allowed,
            texture_map=texture_layer.astype(np.float32),
            clarity_map=clarity_delta.astype(np.float32),
            dehaze_map=(
                dehaze_fields.veil_excess
                if dehaze_fields is not None
                else cache.dehaze_layer
            ),
            star_protection=star_maps,
            cache=cache,
            elapsed_ms=(time.perf_counter() - start) * 1000,
        )

    def render_recipe(
        self,
        source: SourceSnapshot | ArrayLike,
        recipe: ProcessingRecipe,
        *,
        cancellation: CancellationLike | None = None,
    ) -> RenderResult:
        """Replay a global recipe and its ordered local passes from source."""

        original = (
            source.rgb if isinstance(source, SourceSnapshot) else validate_rgb(source)
        )
        _check_cancel(cancellation)
        result = self.render(
            original,
            recipe.params,
            advanced=recipe.advanced,
            protection=recipe.protection,
            cancellation=cancellation,
        )
        for local in recipe.local_passes:
            _check_cancel(cancellation)
            weight = build_full_resolution_lasso_weight_map(
                result.rgb.shape[1], result.rgb.shape[0], local.lasso
            )
            result = self.render(
                result.rgb,
                local.params,
                advanced=local.advanced,
                protection=local.protection,
                lasso_weight=weight,
                cancellation=cancellation,
            )
        return result

    def render_preview(
        self,
        rgb: ArrayLike,
        params: EffectParameters,
        *,
        advanced: AdvancedParameters | None = None,
        protection: ProtectionParameters | None = None,
        max_edge: int = 900,
        source_region: tuple[int, int, int, int] | None = None,
        cancellation: CancellationLike | None = None,
    ) -> RenderResult:
        """Render a disposable preview buffer; final replay never uses it."""

        return self.render_preview_recipe(
            rgb,
            ProcessingRecipe(
                params=params,
                advanced=advanced or AdvancedParameters(),
                protection=protection or ProtectionParameters(),
            ),
            max_edge=max_edge,
            source_region=source_region,
            cancellation=cancellation,
        )

    def render_preview_recipe(
        self,
        source: SourceSnapshot | ArrayLike,
        recipe: ProcessingRecipe,
        *,
        max_edge: int = 900,
        cache: LayerCache | None = None,
        source_region: tuple[int, int, int, int] | None = None,
        cancellation: CancellationLike | None = None,
    ) -> RenderResult:
        """Render a bounded preview while preserving ordered local replay."""

        original = (
            source.rgb if isinstance(source, SourceSnapshot) else validate_rgb(source)
        )
        origin_x = 0
        origin_y = 0
        if source_region is not None:
            origin_x, origin_y, region_width, region_height = source_region
            source_height, source_width, _ = original.shape
            if (
                region_width < 1
                or region_height < 1
                or origin_x < 0
                or origin_y < 0
                or origin_x + region_width > source_width
                or origin_y + region_height > source_height
            ):
                raise ValueError("source_region must fit within the source image")
            original = original[
                origin_y : origin_y + region_height,
                origin_x : origin_x + region_width,
                :,
            ]
        _check_cancel(cancellation)
        preview, scale = downsample_rgb_antialias(original, max_edge)
        result = self.render(
            preview,
            recipe.params,
            advanced=recipe.advanced,
            protection=recipe.protection,
            cache=cache,
            sample_scale=scale,
            cancellation=cancellation,
        )
        for local in recipe.local_passes:
            _check_cancel(cancellation)
            lasso = _scale_lasso_geometry(
                local.lasso,
                scale,
                origin_x=origin_x,
                origin_y=origin_y,
            )
            weight = build_full_resolution_lasso_weight_map(
                result.rgb.shape[1], result.rgb.shape[0], lasso
            )
            result = self.render(
                result.rgb,
                local.params,
                advanced=local.advanced,
                protection=local.protection,
                lasso_weight=weight,
                sample_scale=scale,
                cancellation=cancellation,
            )
        return result

    def _restore_dehaze_color(
        self,
        rgb: Float32Image,
        luminance: Float32Map,
        fields: DehazeFields,
        params: EffectParameters,
        advanced: AdvancedParameters,
        protect_sky: bool,
    ) -> Float32Image:
        positive = max(0.0, min(1.25, params.dehaze / 100.0) ** 1.28)
        if positive <= 0:
            return rgb
        tone_keep = np.maximum(
            0.04,
            np.minimum.reduce(
                (
                    fields.highlight_allowed,
                    fields.compact_allowed,
                    1.0
                    - np.asarray(smooth_step(0.70, 0.96, luminance), dtype=np.float32)
                    if protect_sky
                    else np.ones_like(luminance),
                )
            ),
        )
        sat_boost = (
            0.20 * advanced.factor("dehaze_color_restore") * positive * tone_keep
        )
        if params.dehaze_mode in {
            "dehaze_tone_color_combo",
            "dehaze_protected_tone_color",
            "dehaze_color_separation",
        }:
            sat_boost += (
                0.42
                * positive
                * (
                    0.45
                    + 0.55
                    * np.asarray(
                        smooth_step(
                            0.03,
                            0.22,
                            np.max(rgb, axis=-1) - np.min(rgb, axis=-1),
                        ),
                        dtype=np.float32,
                    )
                )
            )
        if protect_sky:
            sat_boost *= 1.0 - 0.55 * np.asarray(
                smooth_step(0.78, 0.99, luminance), dtype=np.float32
            )
        output = luminance[..., None] + (rgb - luminance[..., None]) * (
            1.0 + sat_boost[..., None]
        )
        return np.clip(output, 0.0, 1.0).astype(np.float32)


__all__ = [
    "AceEngine",
    "CancellationToken",
    "LayerCache",
    "ProcessingCancelled",
    "RenderResult",
]
