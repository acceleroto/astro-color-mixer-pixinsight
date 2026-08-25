from __future__ import annotations

import sys
from types import SimpleNamespace

import numpy as np
import pytest

from ace_siril.core.engine import AceEngine
from ace_siril.models import EffectParameters
from ace_siril.siril_adapter import (
    FakeSirilHost,
    HostOperationError,
    OutOfRangeHostImageError,
    SirilAdapter,
    SourceChangedError,
)
from tests.fixtures.synthetic import gradient_scene


class OutOfRangeFakeSirilHost(FakeSirilHost):
    def __init__(self, raw: np.ndarray) -> None:
        super().__init__(np.zeros_like(raw))
        self._data = self._encode(raw)


def test_connect_initializes_the_siril_interface(monkeypatch) -> None:
    class ConnectedHost(FakeSirilHost):
        connected = False

        def connect(self) -> None:
            self.connected = True

    interface = ConnectedHost(gradient_scene(4, 5))
    module = SimpleNamespace(
        check_module_version=lambda requirement: requirement == ">=1.0.25",
        SirilInterface=lambda: interface,
    )
    monkeypatch.setitem(sys.modules, "sirilpy", module)

    adapter = SirilAdapter.connect()

    assert interface.connected
    assert adapter.host is interface
    assert adapter._origin == "bottom-left"


def test_snapshot_reads_under_lock_and_owns_immutable_pixels() -> None:
    host = FakeSirilHost(gradient_scene())
    adapter = SirilAdapter(host)

    snapshot = adapter.load_snapshot()

    assert host.lock_acquires == host.lock_releases == 1
    assert host.lock_depth == 0
    assert snapshot.rgb.flags.writeable is False
    with pytest.raises(ValueError):
        snapshot.rgb[0, 0, 0] = 0.0


def test_out_of_range_float_input_requires_and_remembers_rescaling() -> None:
    raw = np.asarray(
        [
            [[-1.0, 1.0, 3.0], [0.0, 2.0, 1.0]],
            [[0.5, 1.5, 2.5], [1.0, 1.0, 1.0]],
        ],
        dtype=np.float32,
    )
    host = OutOfRangeFakeSirilHost(raw)
    adapter = SirilAdapter(host)

    with pytest.raises(OutOfRangeHostImageError) as error:
        adapter.load_snapshot()

    assert error.value.minimum == pytest.approx(-1.0)
    assert error.value.maximum == pytest.approx(3.0)

    snapshot = adapter.load_snapshot(float_normalization="rescale")
    expected = np.clip((raw + 1.0) / 4.0, 0.0, 1.0)
    np.testing.assert_allclose(snapshot.rgb, expected)
    assert adapter.revalidate(snapshot.identity) == snapshot.identity


def test_chw_bottom_left_host_layout_is_canonicalized() -> None:
    source = gradient_scene(8, 10)
    host = FakeSirilHost(
        source,
        layout="CHW",
        channel_order="BGR",
        origin="bottom-left",
    )
    adapter = SirilAdapter(
        host, layout="CHW", channel_order="BGR", origin="bottom-left"
    )

    snapshot = adapter.load_snapshot()

    np.testing.assert_array_equal(snapshot.rgb, source)


def test_source_change_blocks_in_place_application() -> None:
    source = gradient_scene(16, 20)
    host = FakeSirilHost(source)
    adapter = SirilAdapter(host)
    snapshot = adapter.load_snapshot()
    changed = np.clip(source + 0.01, 0, 1).astype(np.float32)
    host.mutate_source(changed)

    with pytest.raises(SourceChangedError):
        adapter.apply_to_target(snapshot, source)

    assert host.set_calls == 0


def test_in_place_application_saves_a_siril_undo_state() -> None:
    source = gradient_scene(16, 20)
    host = FakeSirilHost(source)
    adapter = SirilAdapter(host)
    snapshot = adapter.load_snapshot()
    result = np.clip(source + 0.01, 0, 1).astype(np.float32)

    adapter.apply_to_target(snapshot, result)

    assert host.undo_messages == ["Astro Contrast Enhancer: Apply"]
    assert host.set_calls == 1


def test_in_place_application_rejects_a_failed_undo_checkpoint() -> None:
    class UndoRejectingHost(FakeSirilHost):
        def undo_save_state(self, message: str) -> bool:
            return False

    source = gradient_scene(8, 10)
    host = UndoRejectingHost(source)
    adapter = SirilAdapter(host)
    snapshot = adapter.load_snapshot()

    with pytest.raises(HostOperationError, match="undo state"):
        adapter.apply_to_target(snapshot, source)

    assert host.set_calls == 0


def test_new_result_is_safe_and_does_not_replace_host_source(tmp_path) -> None:
    source = gradient_scene(12, 14)
    host = FakeSirilHost(source)
    adapter = SirilAdapter(host)
    snapshot = adapter.load_snapshot()
    result = AceEngine().render(snapshot.rgb, EffectParameters(texture=25)).rgb
    destination = tmp_path / "ace-result.fits"

    saved = adapter.save_as_new_result(snapshot, result, destination)

    assert saved == destination
    assert destination.is_file()
    assert host.set_calls == 0
    np.testing.assert_array_equal(adapter.load_snapshot().rgb, source)
    assert not destination.with_name(destination.name + ".ace-partial").exists()


def test_new_result_normalizes_fits_suffix_and_forwards_header(tmp_path) -> None:
    source = gradient_scene(8, 10)
    host = FakeSirilHost(source, fits_header="SIMPLE  =                    T")
    adapter = SirilAdapter(host)
    snapshot = adapter.load_snapshot()
    destination = tmp_path / "result"

    saved = adapter.save_as_new_result(snapshot, source, destination)

    assert saved == tmp_path / "result.fits"
    assert saved.is_file()
    assert all(not path.exists() for path in host.saved_paths)


def test_new_result_rejects_missing_header_and_cleans_up(tmp_path) -> None:
    source = gradient_scene(8, 10)
    host = FakeSirilHost(source, fits_header=None)
    adapter = SirilAdapter(host)
    snapshot = adapter.load_snapshot()
    destination = tmp_path / "missing-header.fits"

    with pytest.raises(HostOperationError, match="FITS header"):
        adapter.save_as_new_result(snapshot, source, destination)

    assert not destination.exists()
    assert not list(tmp_path.glob(".*ace-partial*"))


def test_new_result_rejects_a_false_host_save_result(tmp_path) -> None:
    class RejectingHost(FakeSirilHost):
        def save_image_file(self, data, header=None, filename=None):
            return False

    source = gradient_scene(8, 10)
    host = RejectingHost(source)
    adapter = SirilAdapter(host)
    snapshot = adapter.load_snapshot()
    destination = tmp_path / "rejected.fits"

    with pytest.raises(HostOperationError, match="rejected"):
        adapter.save_as_new_result(snapshot, source, destination)

    assert not destination.exists()
    assert not list(tmp_path.glob(".*ace-partial*"))
