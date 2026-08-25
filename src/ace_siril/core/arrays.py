"""Canonical array contracts at the numerical-engine boundary."""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

Float32Image = NDArray[np.float32]
Float32Map = NDArray[np.float32]
Layout = Literal["HWC", "CHW"]
FloatNormalization = Literal["strict", "rescale", "positive-rescale"]


class OutOfRangeRGBError(ValueError):
    """Raised when finite floating-point RGB data is outside ``[0, 1]``."""

    def __init__(self, minimum: float, maximum: float) -> None:
        self.minimum = minimum
        self.maximum = maximum
        super().__init__(
            "RGB data must be normalized to [0, 1] "
            f"(observed min={minimum:g}, max={maximum:g})"
        )


def validate_rgb(
    rgb: ArrayLike,
    *,
    require_float32: bool = False,
    require_writable: bool | None = None,
) -> Float32Image:
    """Validate and return a canonical ``(height, width, 3)`` RGB array.

    The numerical engine never mutates the returned value. A copy is made so
    callers can safely reuse their Siril-owned buffer after the host lock is
    released.
    """

    array = np.asarray(rgb)
    if array.ndim != 3 or array.shape[2] != 3:
        raise ValueError(
            f"RGB data must have shape (height, width, 3), got {array.shape}"
        )
    if array.shape[0] < 1 or array.shape[1] < 1:
        raise ValueError("RGB data must have positive dimensions")
    if not np.issubdtype(array.dtype, np.number):
        raise TypeError(f"RGB data must be numeric, got {array.dtype}")
    if not np.isfinite(array).all():
        raise ValueError("RGB data must contain only finite values")
    if np.min(array) < 0 or np.max(array) > 1:
        raise ValueError("RGB data must be normalized to [0, 1]")
    if require_float32 and array.dtype != np.float32:
        raise TypeError(f"RGB data must have dtype float32, got {array.dtype}")
    if require_writable is True and not array.flags.writeable:
        raise ValueError("RGB data must be writable")
    if require_writable is False and array.flags.writeable:
        raise ValueError("RGB data must be read-only")
    return np.array(array, dtype=np.float32, copy=True, order="C")


def canonical_rgb(
    data: ArrayLike,
    *,
    layout: Layout = "HWC",
    channel_order: str = "RGB",
    origin: Literal["top-left", "bottom-left"] = "top-left",
    float_normalization: FloatNormalization = "strict",
) -> Float32Image:
    """Convert host image data to the canonical ACE array contract.

    Integer host data is normalized by its dtype range as before. Floating
    point data is strict by default; callers that have explicitly obtained
    consent to normalize it may choose ``"rescale"`` or
    ``"positive-rescale"``.
    """

    array = np.asarray(data)
    if float_normalization not in {"strict", "rescale", "positive-rescale"}:
        raise ValueError(
            "float_normalization must be strict, rescale, or positive-rescale"
        )
    if layout == "CHW":
        if array.ndim != 3 or array.shape[0] != 3:
            raise ValueError("CHW RGB data must have shape (3, height, width)")
        array = np.moveaxis(array, 0, 2)
    elif layout != "HWC":
        raise ValueError(f"unsupported RGB layout: {layout}")
    if len(channel_order) != 3 or set(channel_order) != {"R", "G", "B"}:
        raise ValueError("channel_order must be a permutation of RGB")
    channel_indices = [channel_order.index(channel) for channel in "RGB"]
    array = np.asarray(array)[..., channel_indices]
    if origin == "bottom-left":
        array = array[::-1, :, :]
    elif origin != "top-left":
        raise ValueError(f"unsupported image origin: {origin}")
    if np.issubdtype(array.dtype, np.integer):
        if np.min(array) < 0:
            raise ValueError("integer RGB data must be non-negative")
        array = array.astype(np.float32) / np.iinfo(array.dtype).max
    elif np.issubdtype(array.dtype, np.floating):
        if np.isfinite(array).all():
            minimum = float(np.min(array))
            maximum = float(np.max(array))
            if minimum < 0 or maximum > 1:
                if float_normalization == "strict":
                    raise OutOfRangeRGBError(minimum, maximum)
                array = _normalize_float_rgb(
                    array,
                    minimum=minimum,
                    mode=float_normalization,
                )
    return validate_rgb(array)


def _normalize_float_rgb(
    array: np.ndarray,
    *,
    minimum: float,
    mode: Literal["rescale", "positive-rescale"],
) -> np.ndarray:
    """Normalize finite floating-point RGB data without mutating the input."""

    output = np.array(array, dtype=np.float32, copy=True, order="C")
    if mode == "positive-rescale":
        output = np.maximum(output, 0.0)
        scale = max(1.0, float(np.max(output)))
        if scale > 1.0:
            output /= scale
    else:
        if minimum < 0:
            output -= np.float32(minimum)
        scale = max(1.0, float(np.max(output)))
        if scale > 1.0:
            output /= scale
    return np.clip(output, 0.0, 1.0)


def canonical_map(data: ArrayLike, *, height: int, width: int) -> Float32Map:
    """Validate a scalar map and return an owning float32 copy."""

    array = np.asarray(data)
    if array.shape != (height, width):
        raise ValueError(
            f"scalar map must have shape {(height, width)}, got {array.shape}"
        )
    if not np.issubdtype(array.dtype, np.number):
        raise TypeError("scalar maps must be numeric")
    if not np.isfinite(array).all():
        raise ValueError("scalar maps must contain finite values")
    return np.array(array, dtype=np.float32, copy=True, order="C")


def readonly(array: ArrayLike, *, dtype: np.dtype[Any] | None = None) -> NDArray[Any]:
    """Return an owning read-only array for immutable snapshots/caches."""

    output = np.array(array, dtype=dtype, copy=True, order="C")
    output.setflags(write=False)
    return output


def ensure_finite_normalized(rgb: Float32Image) -> Float32Image:
    """Validate an existing canonical array without changing its ownership."""

    validate_rgb(rgb, require_float32=True)
    return rgb


__all__ = [
    "Float32Image",
    "Float32Map",
    "FloatNormalization",
    "canonical_map",
    "canonical_rgb",
    "ensure_finite_normalized",
    "OutOfRangeRGBError",
    "readonly",
    "validate_rgb",
]
