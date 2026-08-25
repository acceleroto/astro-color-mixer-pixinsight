"""Lazy Siril host adapter with explicit snapshot and output safety."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import numpy as np

from .core.arrays import (
    FloatNormalization,
    OutOfRangeRGBError,
    canonical_rgb,
    validate_rgb,
)
from .models import SourceIdentity, SourceSnapshot, source_identity_from_rgb


class AdapterError(RuntimeError):
    """Base class for host boundary failures."""


class HostUnavailableError(AdapterError):
    """Raised when sirilpy is not available in the current process."""


class NoImageError(AdapterError):
    """Raised when no RGB image is loaded."""


class SourceChangedError(AdapterError):
    """Raised when the host source differs from the snapshot being applied."""


class InvalidHostImageError(AdapterError):
    """Raised when host data violates the canonical RGB contract."""


class OutOfRangeHostImageError(InvalidHostImageError):
    """Raised when finite host floats need an explicit normalization choice."""

    def __init__(self, minimum: float, maximum: float) -> None:
        self.minimum = minimum
        self.maximum = maximum
        super().__init__(
            "RGB data is outside ACE's [0, 1] range "
            f"(observed min={minimum:g}, max={maximum:g}); "
            "explicit rescaling is required"
        )


class HostOperationError(AdapterError):
    """Raised when a host read/write operation fails."""


@runtime_checkable
class SirilHost(Protocol):
    def image_lock(self) -> AbstractContextManager[None]: ...

    def get_image_pixeldata(self, *args: Any, **kwargs: Any) -> Any: ...

    def get_image_fits_header(self, return_as: str = "str") -> Any: ...

    def undo_save_state(self, message: str) -> Any: ...

    def set_image_pixeldata(self, image_data: Any) -> Any: ...

    def save_image_file(
        self, data: Any, header: Any = None, filename: str | None = None
    ) -> Any: ...


@dataclass(frozen=True)
class HostImageDescription:
    view_id: str
    source_revision: str
    metadata: Mapping[str, str]


class SirilAdapter:
    """Translate Siril's lazy host API into immutable ACE snapshots."""

    def __init__(
        self,
        host: SirilHost,
        *,
        layout: str = "CHW",
        channel_order: str = "RGB",
        origin: str = "top-left",
        float_normalization: FloatNormalization = "strict",
    ) -> None:
        if layout not in {"HWC", "CHW"}:
            raise ValueError("layout must be HWC or CHW")
        if origin not in {"top-left", "bottom-left"}:
            raise ValueError("origin must be top-left or bottom-left")
        if float_normalization not in {
            "strict",
            "rescale",
            "positive-rescale",
        }:
            raise ValueError(
                "float_normalization must be strict, rescale, or positive-rescale"
            )
        self._host = host
        self._layout = layout
        self._channel_order = channel_order
        self._origin = origin
        self._float_normalization = float_normalization

    @classmethod
    def connect(cls, **kwargs: Any) -> SirilAdapter:
        """Create an adapter without importing sirilpy outside Siril."""

        try:
            import sirilpy as siril
        except ImportError as error:
            raise HostUnavailableError(
                "sirilpy is only available when this script runs inside Siril"
            ) from error
        checker = getattr(siril, "check_module_version", None)
        if callable(checker) and not checker(">=1.0.25"):
            raise HostUnavailableError("sirilpy >= 1.0.25 is required")
        interface = siril.SirilInterface()
        connect = getattr(interface, "connect", None)
        if callable(connect):
            try:
                connect()
            except Exception as error:
                raise HostUnavailableError(
                    "unable to connect the Siril Python interface"
                ) from error
        kwargs.setdefault("origin", "bottom-left")
        return cls(interface, **kwargs)

    @property
    def host(self) -> SirilHost:
        return self._host

    def load_snapshot(
        self,
        *,
        view_id: str | None = None,
        float_normalization: FloatNormalization | None = None,
    ) -> SourceSnapshot:
        """Read and copy the active RGB image while holding Siril's lock.

        Passing ``float_normalization`` updates the adapter policy for this
        session. This lets source revalidation use the same in-memory
        conversion that was explicitly approved for the initial snapshot.
        """

        if float_normalization is not None:
            if float_normalization not in {
                "strict",
                "rescale",
                "positive-rescale",
            }:
                raise ValueError(
                    "float_normalization must be strict, rescale, or positive-rescale"
                )
            self._float_normalization = float_normalization
        try:
            with self._host.image_lock():
                identity, rgb = self._read_identity_under_lock(view_id)
        except (ValueError, TypeError) as error:
            raise InvalidHostImageError(str(error)) from error
        except AdapterError:
            raise
        except Exception as error:
            raise self._map_host_error(error, "read image pixels") from error
        return SourceSnapshot(identity=identity, rgb=rgb)

    def revalidate(self, expected: SourceIdentity) -> SourceIdentity:
        """Read current host identity under lock without retaining host memory."""

        current = self.load_snapshot(view_id=expected.view_id)
        if current.identity != expected:
            raise SourceChangedError(
                "the Siril source changed after the snapshot was taken"
            )
        return current.identity

    def save_as_new_result(
        self,
        expected: SourceSnapshot,
        result_rgb: np.ndarray,
        filename: str | os.PathLike[str],
        *,
        header: Any = None,
    ) -> Path:
        """Save a result without replacing the loaded Siril image."""

        result = validate_rgb(result_rgb)
        if result.shape != expected.rgb.shape:
            raise InvalidHostImageError("result dimensions do not match the source")
        if header is not None and not isinstance(header, str):
            raise InvalidHostImageError("FITS header must be a string")
        destination = self._normalize_fits_path(filename)
        temporary = destination.with_name(
            f".{destination.stem}.ace-partial{destination.suffix}"
        )
        candidates = self._output_candidates(temporary)
        try:
            with self._host.image_lock():
                current_identity, _ = self._read_identity_under_lock(
                    expected.identity.view_id
                )
                if current_identity != expected.identity:
                    raise SourceChangedError(
                        "the Siril source changed before saving the new result"
                    )
                header_text = header or self._read_host_header_under_lock()
            for candidate in candidates:
                if candidate.exists():
                    candidate.unlink()
            saved = self._host.save_image_file(
                self._to_host_layout(result), header_text, str(temporary)
            )
            if saved is False:
                raise HostOperationError("Siril rejected the new result")
            written = next(
                (candidate for candidate in candidates if candidate.exists()), None
            )
            if written is None:
                raise HostOperationError(
                    "Siril save_image_file returned without creating the result"
                )
            written.replace(destination)
            for candidate in candidates:
                if candidate != written and candidate.exists():
                    candidate.unlink()
        except AdapterError:
            for candidate in candidates:
                if candidate.exists():
                    candidate.unlink()
            raise
        except Exception as error:
            for candidate in candidates:
                if candidate.exists():
                    candidate.unlink()
            raise self._map_host_error(error, "save new result") from error
        return destination

    def apply_to_target(
        self, expected: SourceSnapshot, result_rgb: np.ndarray
    ) -> SourceIdentity:
        """Replace the host image only if its identity still matches."""

        result = validate_rgb(result_rgb)
        if result.shape != expected.rgb.shape:
            raise InvalidHostImageError("result dimensions do not match the source")
        try:
            with self._host.image_lock():
                current_identity, _ = self._read_identity_under_lock(
                    expected.identity.view_id
                )
                if current_identity != expected.identity:
                    raise SourceChangedError(
                        "the Siril source changed before in-place application"
                    )
                undo_save_state = getattr(self._host, "undo_save_state", None)
                if not callable(undo_save_state):
                    raise HostOperationError("Siril does not expose undo state support")
                saved = undo_save_state("Astro Contrast Enhancer: Apply")
                if saved is False:
                    raise HostOperationError(
                        "Siril rejected the undo state for this Apply"
                    )
                self._host.set_image_pixeldata(self._to_host_layout(result))
        except (SourceChangedError, InvalidHostImageError):
            raise
        except Exception as error:
            raise self._map_host_error(error, "apply result to target") from error
        return current_identity

    def _read_identity_under_lock(
        self, view_id: str | None
    ) -> tuple[SourceIdentity, np.ndarray]:
        raw = self._host.get_image_pixeldata()
        description = self._describe_host_image(view_id)
        try:
            rgb = canonical_rgb(
                raw,
                layout=self._layout,  # type: ignore[arg-type]
                channel_order=self._channel_order,
                origin=self._origin,  # type: ignore[arg-type]
                float_normalization=self._float_normalization,
            )
        except OutOfRangeRGBError as error:
            raise OutOfRangeHostImageError(error.minimum, error.maximum) from error
        identity = source_identity_from_rgb(
            description.view_id,
            rgb,
            source_revision=description.source_revision,
            metadata=description.metadata,
        )
        return identity, rgb

    def _read_host_header_under_lock(self) -> str:
        getter = getattr(self._host, "get_image_fits_header", None)
        if not callable(getter):
            raise HostOperationError("Siril does not expose the active FITS header")
        header = getter(return_as="str")
        if not isinstance(header, str) or not header.strip():
            raise HostOperationError("the active image has no usable FITS header")
        return header

    @staticmethod
    def _normalize_fits_path(filename: str | os.PathLike[str]) -> Path:
        destination = Path(filename)
        if destination.suffix.lower() not in {".fit", ".fits", ".fts"}:
            destination = Path(f"{destination}.fits")
        if len(str(destination).encode("utf-8")) > 255:
            raise InvalidHostImageError("Siril output paths must be at most 255 bytes")
        return destination

    @staticmethod
    def _output_candidates(temporary: Path) -> tuple[Path, ...]:
        return (
            temporary,
            Path(f"{temporary}.fit"),
            Path(f"{temporary}.fits"),
            Path(f"{temporary}.fts"),
            Path(f"{temporary}.fz"),
            Path(f"{temporary}.fits.fz"),
            Path(f"{temporary}.fit.fz"),
            Path(f"{temporary}.fts.fz"),
        )

    def _describe_host_image(self, view_id: str | None) -> HostImageDescription:
        metadata: dict[str, str] = {}
        describe = getattr(self._host, "describe_image", None)
        if callable(describe):
            raw_description = describe()
            if isinstance(raw_description, Mapping):
                metadata = {
                    str(key): str(value) for key, value in raw_description.items()
                }
        host_id = view_id or metadata.get("view_id") or metadata.get("id") or "active"
        revision = metadata.get("source_revision") or metadata.get("filename") or ""
        return HostImageDescription(host_id, revision, metadata)

    def _to_host_layout(self, rgb: np.ndarray) -> np.ndarray:
        """Convert canonical ACE pixels back to the configured Siril layout."""

        output = np.asarray(rgb, dtype=np.float32)
        if self._origin == "bottom-left":
            output = output[::-1, :, :]
        if self._channel_order != "RGB":
            inverse = np.empty(3, dtype=np.intp)
            for canonical_index, host_channel in enumerate("RGB"):
                inverse[self._channel_order.index(host_channel)] = canonical_index
            output = output[..., inverse]
        if self._layout == "CHW":
            output = np.moveaxis(output, -1, 0)
        return np.array(output, dtype=np.float32, copy=True, order="C")

    @staticmethod
    def _map_host_error(error: Exception, operation: str) -> AdapterError:
        name = type(error).__name__.lower()
        if "noimage" in name or "no_image" in name:
            return NoImageError(f"unable to {operation}: no Siril image is loaded")
        return HostOperationError(f"unable to {operation}: {error}")


class FakeSirilHost:
    """Small fake host used for adapter, cancellation, and output tests."""

    def __init__(
        self,
        rgb: np.ndarray,
        *,
        view_id: str = "fake-active",
        source_revision: str = "fake-revision",
        metadata: Mapping[str, str] | None = None,
        layout: str = "CHW",
        channel_order: str = "RGB",
        origin: str = "top-left",
        fits_header: str | None = "SIMPLE  =                    T",
    ) -> None:
        if layout not in {"HWC", "CHW"}:
            raise ValueError("fake host layout must be HWC or CHW")
        if origin not in {"top-left", "bottom-left"}:
            raise ValueError("fake host origin must be top-left or bottom-left")
        if len(channel_order) != 3 or set(channel_order) != {"R", "G", "B"}:
            raise ValueError("fake host channel_order must be a permutation of RGB")
        self._layout = layout
        self._channel_order = channel_order
        self._origin = origin
        self._fits_header = fits_header
        self._data = self._encode(canonical_rgb(rgb, layout="HWC"))
        self._description: dict[str, str] = {
            "view_id": view_id,
            "source_revision": source_revision,
            **{str(key): str(value) for key, value in (metadata or {}).items()},
        }
        self.lock_depth = 0
        self.lock_acquires = 0
        self.lock_releases = 0
        self.set_calls = 0
        self.undo_messages: list[str] = []
        self.saved_paths: list[Path] = []

    @contextmanager
    def image_lock(self) -> Iterator[None]:
        self.lock_depth += 1
        self.lock_acquires += 1
        try:
            yield
        finally:
            self.lock_depth -= 1
            self.lock_releases += 1

    def get_image_pixeldata(self, *args: Any, **kwargs: Any) -> np.ndarray:
        return np.array(self._data, copy=True)

    def get_image_fits_header(self, return_as: str = "str") -> str | None:
        if return_as != "str":
            raise ValueError("fake host only supports string FITS headers")
        return self._fits_header

    def set_image_pixeldata(self, image_data: Any) -> None:
        if self.lock_depth < 1:
            raise RuntimeError("fake host requires image lock for writes")
        self._data = np.array(image_data, dtype=np.float32, copy=True)
        self.set_calls += 1
        self._description["source_revision"] = hashlib.sha256(
            self._data.tobytes()
        ).hexdigest()

    def undo_save_state(self, message: str) -> bool:
        if self.lock_depth < 1:
            raise RuntimeError("fake host requires image lock for undo state")
        self.undo_messages.append(message)
        return True

    def save_image_file(
        self, data: Any, header: Any = None, filename: str | None = None
    ) -> bool:
        if filename is None:
            raise ValueError("filename is required")
        if not isinstance(header, str) or not header.strip():
            raise ValueError("header is required")
        if Path(filename).suffix.lower() not in {".fit", ".fits", ".fts"}:
            raise ValueError("filename must have a FITS suffix")
        path = Path(filename)
        with path.open("wb") as stream:
            np.save(stream, np.asarray(data, dtype=np.float32), allow_pickle=False)
            stream.write(json.dumps({"header": header}).encode())
        self.saved_paths.append(path)
        return True

    def describe_image(self) -> Mapping[str, str]:
        return dict(self._description)

    def mutate_source(self, rgb: np.ndarray) -> None:
        self._data = self._encode(canonical_rgb(rgb, layout="HWC"))
        self._description["source_revision"] = hashlib.sha256(
            self._data.tobytes()
        ).hexdigest()

    def _encode(self, rgb: np.ndarray) -> np.ndarray:
        output = rgb[::-1, :, :] if self._origin == "bottom-left" else rgb
        if self._channel_order != "RGB":
            inverse = np.empty(3, dtype=np.intp)
            for canonical_index, host_channel in enumerate("RGB"):
                inverse[self._channel_order.index(host_channel)] = canonical_index
            output = output[..., inverse]
        if self._layout == "CHW":
            output = np.moveaxis(output, -1, 0)
        return np.array(output, dtype=np.float32, copy=True, order="C")


__all__ = [
    "AdapterError",
    "FakeSirilHost",
    "HostOperationError",
    "HostUnavailableError",
    "InvalidHostImageError",
    "NoImageError",
    "OutOfRangeHostImageError",
    "SirilAdapter",
    "SirilHost",
    "SourceChangedError",
]
