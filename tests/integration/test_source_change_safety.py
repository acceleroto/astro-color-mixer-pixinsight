from __future__ import annotations

import numpy as np
import pytest

from ace_siril.siril_adapter import FakeSirilHost, SirilAdapter, SourceChangedError
from tests.fixtures.synthetic import gradient_scene


def test_fingerprint_revalidation_rejects_same_shape_replacement() -> None:
    source = gradient_scene(12, 16)
    host = FakeSirilHost(source)
    adapter = SirilAdapter(host)
    snapshot = adapter.load_snapshot()
    replacement = np.roll(source, 1, axis=0)
    host.mutate_source(replacement)

    with pytest.raises(SourceChangedError):
        adapter.revalidate(snapshot.identity)
