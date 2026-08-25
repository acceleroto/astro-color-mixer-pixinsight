"""Immutable public models used by the numerical engine and host adapter."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

Float32Image = NDArray[np.float32]
Float32Map = NDArray[np.float32]

ACE_REFERENCE_VERSION = "0.9.600"
RECIPE_SCHEMA_VERSION = 1

TEXTURE_MODE_CURRENT = "texture_current"
TEXTURE_MODE_DEFAULT = "texture_hybrid_light_fast_test"
TEXTURE_MODE_RAW_DOG = "texture_hybrid_light_fast_dog_source"
TEXTURE_MODE_SMOOTH_DOG_LIGHT = "texture_hybrid_light_fast_smooth_dog_light"
TEXTURE_MODE_SMOOTH_DOG_MEDIUM = "texture_hybrid_light_fast_smooth_dog_source"
TEXTURE_MODE_SMOOTH_DOG_STRONG = "texture_hybrid_light_fast_smooth_dog_strong"
TEXTURE_MODE_PRODUCT_MAP = "texture_hybrid_light_product_slider_map"
TEXTURE_MODE_PRODUCT_MAP_STARS = "texture_hybrid_light_product_slider_map_star_hygiene"
TEXTURE_MODE_SAFE_PRODUCT_STARS = (
    "texture_hybrid_medium_product_slider_map_star_hygiene"
)
TEXTURE_MODE_HIGH_PRODUCT_MAP = "texture_hybrid_high_product_slider_map"
TEXTURE_MODE_PRODUCT_PUNCH = "texture_product_punch"
TEXTURE_MODE_ISOCORE = "texture_artifactsafe_map_core_1p50"
TEXTURE_MODE_COMPACT_GRIDGUARD = "texture_current_compactbright_gridguard_1p50"
TEXTURE_MODE_SIGNALFIX = "texture_signalfix_blend_1p50"

TEXTURE_MODES = frozenset(
    {
        TEXTURE_MODE_CURRENT,
        TEXTURE_MODE_DEFAULT,
        TEXTURE_MODE_RAW_DOG,
        TEXTURE_MODE_SMOOTH_DOG_LIGHT,
        TEXTURE_MODE_SMOOTH_DOG_MEDIUM,
        TEXTURE_MODE_SMOOTH_DOG_STRONG,
        TEXTURE_MODE_PRODUCT_MAP,
        TEXTURE_MODE_PRODUCT_MAP_STARS,
        TEXTURE_MODE_SAFE_PRODUCT_STARS,
        TEXTURE_MODE_HIGH_PRODUCT_MAP,
        TEXTURE_MODE_PRODUCT_PUNCH,
        TEXTURE_MODE_ISOCORE,
        TEXTURE_MODE_COMPACT_GRIDGUARD,
        TEXTURE_MODE_SIGNALFIX,
    }
)

CLARITY_MODE_DEFAULT = "dualzone_highend_1p50"
CLARITY_MODE_CLASSIC = "classic_high_pass"
CLARITY_MODE_PRODUCT_PUNCH = "product_punch"
CLARITY_MODE_V4 = "v4"
CLARITY_MODE_DUALZONE_OPT = "dualzone_opt_safer_bright"
CLARITY_MODE_DUALZONE_BOOST = "dualzone_broadband_boost_guarded"
CLARITY_MODE_DUALZONE_30 = "dualzone_highend_1p30"
CLARITY_MODE_DUALZONE_DUST = "dualzone_safezone_extra_darkdust"
CLARITY_MODE_DUALZONE_50 = "dualzone_highend_1p50"
CLARITY_MODE_V2 = "v2"
CLARITY_MODE_V2_DEPTH = "v2_depth"
CLARITY_MODE_V3_FULL = "v3_full"
CLARITY_MODE_FEATUREFIT = "featurefit_shared_luma_sat_gate"
CLARITY_MODE_FEATUREFIT_TWO_TERM = "featurefit_two_term_luma_sat_gate"

CLARITY_MODES = frozenset(
    {
        CLARITY_MODE_DEFAULT,
        CLARITY_MODE_CLASSIC,
        CLARITY_MODE_PRODUCT_PUNCH,
        CLARITY_MODE_V4,
        CLARITY_MODE_DUALZONE_OPT,
        CLARITY_MODE_DUALZONE_BOOST,
        CLARITY_MODE_DUALZONE_30,
        CLARITY_MODE_DUALZONE_DUST,
        CLARITY_MODE_DUALZONE_50,
        CLARITY_MODE_V2,
        CLARITY_MODE_V2_DEPTH,
        CLARITY_MODE_V3_FULL,
        CLARITY_MODE_FEATUREFIT,
        CLARITY_MODE_FEATUREFIT_TWO_TERM,
    }
)

DEHAZE_MODE_CURRENT = "dehaze_current_ace"
DEHAZE_MODE_GAIN_MATCH = "dehaze_current_gain_match"
DEHAZE_MODE_TONE_COLOR = "dehaze_tone_color_combo"
DEHAZE_MODE_PROTECTED_TONE_COLOR = "dehaze_protected_tone_color"
DEHAZE_MODE_COLOR_SEPARATION = "dehaze_color_separation"
DEHAZE_MODE_TONE_REDISTRIBUTION = "dehaze_tone_redistribution"

DEHAZE_MODES = frozenset(
    {
        DEHAZE_MODE_CURRENT,
        DEHAZE_MODE_GAIN_MATCH,
        DEHAZE_MODE_TONE_COLOR,
        DEHAZE_MODE_PROTECTED_TONE_COLOR,
        DEHAZE_MODE_COLOR_SEPARATION,
        DEHAZE_MODE_TONE_REDISTRIBUTION,
    }
)


def _finite_number(value: float, name: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _bounded(value: float, name: str, low: float, high: float) -> float:
    number = _finite_number(value, name)
    if not low <= number <= high:
        raise ValueError(f"{name} must be in [{low}, {high}], got {number}")
    return number


def _integer_bounded(value: int, name: str, low: int, high: int) -> int:
    number = int(value)
    if number != value or not low <= number <= high:
        raise ValueError(f"{name} must be an integer in [{low}, {high}]")
    return number


@dataclass(frozen=True)
class EffectParameters:
    """The three visible ACE sliders and their algorithm selectors."""

    texture: int = 0
    clarity: int = 0
    dehaze: int = 0
    texture_mode: str = TEXTURE_MODE_DEFAULT
    clarity_mode: str = CLARITY_MODE_DEFAULT
    dehaze_mode: str = DEHAZE_MODE_PROTECTED_TONE_COLOR

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "texture", _integer_bounded(self.texture, "texture", -100, 100)
        )
        object.__setattr__(
            self, "clarity", _integer_bounded(self.clarity, "clarity", -150, 150)
        )
        object.__setattr__(
            self, "dehaze", _integer_bounded(self.dehaze, "dehaze", -100, 100)
        )
        if self.texture_mode not in TEXTURE_MODES:
            raise ValueError(f"unknown Texture mode: {self.texture_mode}")
        if self.clarity_mode not in CLARITY_MODES:
            raise ValueError(f"unknown Clarity mode: {self.clarity_mode}")
        if self.dehaze_mode not in DEHAZE_MODES:
            raise ValueError(f"unknown Dehaze mode: {self.dehaze_mode}")

    @property
    def has_effect(self) -> bool:
        return bool(self.texture or self.clarity or self.dehaze)


@dataclass(frozen=True)
class AdvancedParameters:
    """ACE advanced controls, expressed as source-compatible percentages."""

    texture_scale: float = 100.0
    clarity_scale: float = 100.0
    clarity_response: str = "balanced"
    dehaze_veil_size: float = 100.0
    dehaze_veil_strength: float = 100.0
    dehaze_highlight_protect: float = 100.0
    dehaze_compact_protect: float = 100.0
    dehaze_veil_confidence: float = 100.0
    dehaze_color_restore: float = 100.0
    dehaze_haze_add_back: float = 100.0
    sky_protection_strength: float = 100.0
    dark_patch_guard_strength: float = 100.0
    star_protection_strength: float = 100.0
    halo_protection_strength: float = 100.0
    protection_softness: float = 100.0
    overall_protection_strength: float = 100.0

    def __post_init__(self) -> None:
        percentage_fields = (
            "texture_scale",
            "clarity_scale",
            "dehaze_veil_size",
            "dehaze_veil_strength",
            "dehaze_highlight_protect",
            "dehaze_compact_protect",
            "dehaze_veil_confidence",
            "dehaze_color_restore",
            "dehaze_haze_add_back",
            "sky_protection_strength",
            "dark_patch_guard_strength",
            "star_protection_strength",
            "halo_protection_strength",
            "protection_softness",
            "overall_protection_strength",
        )
        for name in percentage_fields:
            object.__setattr__(
                self, name, _bounded(getattr(self, name), name, 50.0, 150.0)
            )
        if self.clarity_response not in {"light", "balanced", "strong"}:
            raise ValueError(f"unknown Clarity response: {self.clarity_response}")

    def factor(self, name: str) -> float:
        """Return the source's percentage-to-factor conversion."""

        return min(1.5, max(0.5, float(getattr(self, name)) / 100.0))

    def is_default(self) -> bool:
        return self == type(self)()


@dataclass(frozen=True)
class ProtectionParameters:
    """Protection switches and input mode used by one render operation."""

    protect_sky: bool = True
    prevent_dark: bool = True
    input_type: str = "starless"
    protect_stars: bool = True
    protect_halos: bool = True

    def __post_init__(self) -> None:
        if self.input_type not in {"stars", "starless"}:
            raise ValueError("input_type must be 'stars' or 'starless'")

    @property
    def stars_active(self) -> bool:
        return self.input_type == "stars" and self.protect_stars


@dataclass(frozen=True)
class LassoPoint:
    x: float
    y: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "x", _finite_number(self.x, "lasso x"))
        object.__setattr__(self, "y", _finite_number(self.y, "lasso y"))


@dataclass(frozen=True)
class LassoGeometry:
    """A source-coordinate lasso, including the ACE feather semantics."""

    points: tuple[LassoPoint, ...] = ()
    feather: float = 75.0
    inverted: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "points",
            tuple(
                point if isinstance(point, LassoPoint) else LassoPoint(*point)
                for point in self.points
            ),
        )
        object.__setattr__(self, "feather", _bounded(self.feather, "feather", 0, 150))

    @property
    def is_valid(self) -> bool:
        if len(self.points) < 3:
            return False
        area = 0.0
        for index, point in enumerate(self.points):
            previous = self.points[index - 1]
            area += previous.x * point.y - point.x * previous.y
        xs = [point.x for point in self.points]
        ys = [point.y for point in self.points]
        return (
            abs(area) * 0.5 >= 144
            and max(xs) - min(xs) >= 10
            and max(ys) - min(ys) >= 10
        )


@dataclass(frozen=True)
class LocalPass:
    """One committed local edit replayed after the global adjustment."""

    params: EffectParameters
    advanced: AdvancedParameters = AdvancedParameters()
    protection: ProtectionParameters = ProtectionParameters()
    lasso: LassoGeometry = LassoGeometry()
    algorithm_version: str = ACE_REFERENCE_VERSION

    def __post_init__(self) -> None:
        if not self.lasso.is_valid:
            raise ValueError("a committed local pass requires a valid lasso")
        if not self.params.has_effect:
            raise ValueError("a committed local pass requires a visible effect")


@dataclass(frozen=True)
class ProcessingRecipe:
    """Serializable immutable global recipe plus ordered local passes."""

    params: EffectParameters = EffectParameters()
    advanced: AdvancedParameters = AdvancedParameters()
    protection: ProtectionParameters = ProtectionParameters()
    local_passes: tuple[LocalPass, ...] = ()
    algorithm_version: str = ACE_REFERENCE_VERSION
    schema_version: int = RECIPE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != RECIPE_SCHEMA_VERSION:
            raise ValueError(f"unsupported recipe schema: {self.schema_version}")
        if not self.algorithm_version:
            raise ValueError("algorithm_version must not be empty")
        object.__setattr__(self, "local_passes", tuple(self.local_passes))

    @property
    def has_effect(self) -> bool:
        return self.params.has_effect or bool(self.local_passes)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "algorithm_version": self.algorithm_version,
            "params": _dataclass_dict(self.params),
            "advanced": _dataclass_dict(self.advanced),
            "protection": _dataclass_dict(self.protection),
            "local_passes": [
                {
                    "params": _dataclass_dict(local.params),
                    "advanced": _dataclass_dict(local.advanced),
                    "protection": _dataclass_dict(local.protection),
                    "lasso": {
                        "points": [
                            {"x": point.x, "y": point.y} for point in local.lasso.points
                        ],
                        "feather": local.lasso.feather,
                        "inverted": local.lasso.inverted,
                    },
                    "algorithm_version": local.algorithm_version,
                }
                for local in self.local_passes
            ],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_json(cls, text: str) -> ProcessingRecipe:
        raw = json.loads(text)
        if not isinstance(raw, Mapping):
            raise ValueError("recipe JSON must contain an object")
        return cls.from_dict(raw)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> ProcessingRecipe:
        schema_version = int(raw.get("schema_version", -1))
        params = _effect_from_mapping(_mapping(raw, "params"))
        advanced = _advanced_from_mapping(_mapping(raw, "advanced"))
        protection = _protection_from_mapping(_mapping(raw, "protection"))
        passes: list[LocalPass] = []
        for item in raw.get("local_passes", []):
            if not isinstance(item, Mapping):
                raise ValueError("local_passes entries must be objects")
            lasso_raw = _mapping(item, "lasso")
            points = tuple(
                LassoPoint(float(point["x"]), float(point["y"]))
                for point in lasso_raw.get("points", [])
            )
            lasso = LassoGeometry(
                points=points,
                feather=float(lasso_raw.get("feather", 75)),
                inverted=bool(lasso_raw.get("inverted", False)),
            )
            passes.append(
                LocalPass(
                    params=_effect_from_mapping(_mapping(item, "params")),
                    advanced=_advanced_from_mapping(_mapping(item, "advanced")),
                    protection=_protection_from_mapping(_mapping(item, "protection")),
                    lasso=lasso,
                    algorithm_version=str(
                        item.get("algorithm_version", ACE_REFERENCE_VERSION)
                    ),
                )
            )
        return cls(
            params=params,
            advanced=advanced,
            protection=protection,
            local_passes=tuple(passes),
            algorithm_version=str(raw.get("algorithm_version", ACE_REFERENCE_VERSION)),
            schema_version=schema_version,
        )


def _dataclass_dict(value: Any) -> dict[str, Any]:
    return dict(value.__dict__)


def _mapping(raw: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = raw.get(key, {})
    if not isinstance(value, Mapping):
        raise ValueError(f"{key} must be an object")
    return value


def _effect_from_mapping(raw: Mapping[str, Any]) -> EffectParameters:
    return EffectParameters(
        texture=int(raw.get("texture", 0)),
        clarity=int(raw.get("clarity", 0)),
        dehaze=int(raw.get("dehaze", 0)),
        texture_mode=str(raw.get("texture_mode", TEXTURE_MODE_DEFAULT)),
        clarity_mode=str(raw.get("clarity_mode", CLARITY_MODE_DEFAULT)),
        dehaze_mode=str(raw.get("dehaze_mode", DEHAZE_MODE_PROTECTED_TONE_COLOR)),
    )


def _advanced_from_mapping(raw: Mapping[str, Any]) -> AdvancedParameters:
    defaults = AdvancedParameters()
    values = {
        name: raw.get(name, getattr(defaults, name)) for name in defaults.__dict__
    }
    return AdvancedParameters(**values)


def _protection_from_mapping(raw: Mapping[str, Any]) -> ProtectionParameters:
    return ProtectionParameters(
        protect_sky=bool(raw.get("protect_sky", True)),
        prevent_dark=bool(raw.get("prevent_dark", True)),
        input_type=str(raw.get("input_type", "starless")),
        protect_stars=bool(raw.get("protect_stars", True)),
        protect_halos=bool(raw.get("protect_halos", True)),
    )


@dataclass(frozen=True)
class SourceIdentity:
    """Metadata and content identity for a Siril image snapshot."""

    view_id: str
    width: int
    height: int
    channels: int = 3
    dtype: str = "float32"
    layout: str = "HWC"
    source_revision: str = ""
    metadata_fingerprint: str = ""
    pixel_fingerprint: str = ""

    def __post_init__(self) -> None:
        if not self.view_id:
            raise ValueError("view_id must not be empty")
        if self.width < 1 or self.height < 1:
            raise ValueError("source dimensions must be positive")
        if self.channels != 3:
            raise ValueError("ACE requires three RGB channels")
        if self.dtype != "float32" or self.layout != "HWC":
            raise ValueError("source identity must describe canonical float32 HWC data")


@dataclass(frozen=True)
class SourceSnapshot:
    """An immutable, canonical copy of the source image."""

    identity: SourceIdentity
    rgb: Float32Image

    def __post_init__(self) -> None:
        array = np.asarray(self.rgb)
        if array.dtype != np.float32:
            raise TypeError("SourceSnapshot.rgb must have dtype float32")
        if array.ndim != 3 or array.shape != (
            self.identity.height,
            self.identity.width,
            self.identity.channels,
        ):
            raise ValueError("SourceSnapshot.rgb must have shape (height, width, 3)")
        if not np.isfinite(array).all():
            raise ValueError("SourceSnapshot.rgb must contain only finite values")
        if np.min(array) < 0 or np.max(array) > 1:
            raise ValueError("SourceSnapshot.rgb must be normalized to [0, 1]")
        owned = np.array(array, dtype=np.float32, copy=True, order="C")
        owned.setflags(write=False)
        object.__setattr__(self, "rgb", owned)
        fingerprint = hashlib.sha256(owned.tobytes()).hexdigest()
        if self.identity.pixel_fingerprint != fingerprint:
            object.__setattr__(
                self,
                "identity",
                SourceIdentity(
                    **{
                        **self.identity.__dict__,
                        "pixel_fingerprint": fingerprint,
                    }
                ),
            )

    @property
    def fingerprint(self) -> str:
        return self.identity.pixel_fingerprint

    def copy_pixels(self) -> Float32Image:
        return np.array(self.rgb, dtype=np.float32, copy=True)


def source_identity_from_rgb(
    view_id: str,
    rgb: np.ndarray,
    *,
    source_revision: str = "",
    metadata: Mapping[str, str] | None = None,
) -> SourceIdentity:
    """Create an identity from canonical RGB data without retaining the data."""

    array = np.asarray(rgb, dtype=np.float32)
    metadata_text = json.dumps(
        sorted((str(key), str(value)) for key, value in (metadata or {}).items()),
        separators=(",", ":"),
    )
    return SourceIdentity(
        view_id=view_id,
        width=int(array.shape[1]),
        height=int(array.shape[0]),
        source_revision=source_revision,
        metadata_fingerprint=hashlib.sha256(metadata_text.encode()).hexdigest(),
        pixel_fingerprint=hashlib.sha256(array.tobytes()).hexdigest(),
    )


__all__ = [
    "ACE_REFERENCE_VERSION",
    "AdvancedParameters",
    "CLARITY_MODE_CLASSIC",
    "CLARITY_MODE_DEFAULT",
    "CLARITY_MODE_DUALZONE_30",
    "CLARITY_MODE_DUALZONE_BOOST",
    "CLARITY_MODE_DUALZONE_DUST",
    "CLARITY_MODE_DUALZONE_OPT",
    "CLARITY_MODE_DUALZONE_50",
    "CLARITY_MODE_FEATUREFIT",
    "CLARITY_MODE_FEATUREFIT_TWO_TERM",
    "CLARITY_MODE_PRODUCT_PUNCH",
    "CLARITY_MODE_V2",
    "CLARITY_MODE_V2_DEPTH",
    "CLARITY_MODE_V3_FULL",
    "CLARITY_MODE_V4",
    "DEHAZE_MODE_COLOR_SEPARATION",
    "DEHAZE_MODE_CURRENT",
    "DEHAZE_MODE_GAIN_MATCH",
    "DEHAZE_MODE_PROTECTED_TONE_COLOR",
    "DEHAZE_MODE_TONE_COLOR",
    "DEHAZE_MODE_TONE_REDISTRIBUTION",
    "EffectParameters",
    "Float32Image",
    "Float32Map",
    "LassoGeometry",
    "LassoPoint",
    "LocalPass",
    "ProcessingRecipe",
    "ProtectionParameters",
    "RECIPE_SCHEMA_VERSION",
    "SourceIdentity",
    "SourceSnapshot",
    "TEXTURE_MODE_COMPACT_GRIDGUARD",
    "TEXTURE_MODE_CURRENT",
    "TEXTURE_MODE_DEFAULT",
    "TEXTURE_MODE_HIGH_PRODUCT_MAP",
    "TEXTURE_MODE_ISOCORE",
    "TEXTURE_MODE_PRODUCT_MAP",
    "TEXTURE_MODE_PRODUCT_MAP_STARS",
    "TEXTURE_MODE_PRODUCT_PUNCH",
    "TEXTURE_MODE_RAW_DOG",
    "TEXTURE_MODE_SAFE_PRODUCT_STARS",
    "TEXTURE_MODE_SIGNALFIX",
    "TEXTURE_MODE_SMOOTH_DOG_LIGHT",
    "TEXTURE_MODE_SMOOTH_DOG_MEDIUM",
    "TEXTURE_MODE_SMOOTH_DOG_STRONG",
    "source_identity_from_rgb",
]
