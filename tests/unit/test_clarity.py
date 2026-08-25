from __future__ import annotations

import numpy as np

from ace_siril import AceEngine
from ace_siril.models import (
    CLARITY_MODE_CLASSIC,
    CLARITY_MODE_DEFAULT,
    CLARITY_MODE_PRODUCT_PUNCH,
    CLARITY_MODE_V4,
    EffectParameters,
)
from tests.fixtures.synthetic import gradient_scene


def test_active_clarity_modes_produce_bounded_deltas() -> None:
    source = gradient_scene(24, 30)
    engine = AceEngine()

    for mode in (
        CLARITY_MODE_DEFAULT,
        CLARITY_MODE_CLASSIC,
        CLARITY_MODE_PRODUCT_PUNCH,
        CLARITY_MODE_V4,
    ):
        result = engine.render(
            source,
            EffectParameters(clarity=55, clarity_mode=mode),
        )
        assert np.isfinite(result.clarity_map).all()
        assert np.max(result.clarity_map) <= 0.35
        assert np.min(result.clarity_map) >= -0.35


def test_negative_clarity_does_not_lift_highlights_without_source_room() -> None:
    source = np.full((18, 22, 3), 0.96, dtype=np.float32)
    result = AceEngine().render(source, EffectParameters(clarity=-100))

    assert np.isfinite(result.rgb).all()
    assert float(np.max(result.rgb)) <= 0.96 + 1e-6
