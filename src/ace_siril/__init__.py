"""Astro Contrast Enhancer for Siril."""

from .core.engine import AceEngine, CancellationToken, ProcessingCancelled
from .models import (
    AdvancedParameters,
    EffectParameters,
    LassoGeometry,
    LassoPoint,
    LocalPass,
    ProcessingRecipe,
    ProtectionParameters,
    SourceIdentity,
    SourceSnapshot,
)
from .siril_adapter import (
    FakeSirilHost,
    HostUnavailableError,
    OutOfRangeHostImageError,
    SirilAdapter,
    SourceChangedError,
)
from .version import __version__, __version_label__

__all__ = [
    "AceEngine",
    "AdvancedParameters",
    "CancellationToken",
    "EffectParameters",
    "FakeSirilHost",
    "HostUnavailableError",
    "LassoGeometry",
    "LassoPoint",
    "LocalPass",
    "OutOfRangeHostImageError",
    "ProcessingCancelled",
    "ProcessingRecipe",
    "ProtectionParameters",
    "SirilAdapter",
    "SourceChangedError",
    "SourceIdentity",
    "SourceSnapshot",
    "__version__",
    "__version_label__",
]
