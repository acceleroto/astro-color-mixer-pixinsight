from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from ace_siril import AceEngine
from ace_siril.core.engine import CancellationToken, ProcessingCancelled
from ace_siril.models import EffectParameters, ProcessingRecipe
from ace_siril.siril_adapter import FakeSirilHost, SirilAdapter
from ace_siril.workflow import (
    PreviewCoordinator,
    PreviewDisplayState,
    PreviewRequest,
    apply_recipe,
)
from tests.fixtures.synthetic import gradient_scene


class SlowEngine:
    def __init__(self) -> None:
        self._engine = AceEngine()

    def render_recipe(self, source, recipe, *, cancellation=None):
        time.sleep(0.05)
        return self._engine.render_recipe(source, recipe, cancellation=cancellation)


class PreviewOnlyEngine:
    def __init__(self) -> None:
        self._engine = AceEngine()
        self.preview_calls: list[
            tuple[object | None, tuple[int, int, int, int] | None]
        ] = []

    def render_recipe(self, source, recipe, *, cancellation=None):
        raise AssertionError("interactive preview used full-resolution replay")

    def render_preview_recipe(
        self,
        source,
        recipe,
        *,
        max_edge,
        cache=None,
        source_region=None,
        cancellation=None,
    ):
        self.preview_calls.append((cache, source_region))
        return self._engine.render_preview_recipe(
            source,
            recipe,
            max_edge=max_edge,
            cache=cache,
            source_region=source_region,
            cancellation=cancellation,
        )


def test_preview_display_state_separates_content_from_before_after_view() -> None:
    source = SirilAdapter(FakeSirilHost(gradient_scene(8, 10))).load_snapshot()
    recipe = ProcessingRecipe(params=EffectParameters(texture=20))
    request = PreviewRequest(7, source.fingerprint, recipe, (0, 0, 10, 8))
    after = PreviewDisplayState.from_request(request)
    before = after.with_before(True)

    assert after.content_key == request.content_key
    assert before.content_key == after.content_key
    assert before.display_key != after.display_key
    assert before.show_before
    assert not after.show_before


def test_preview_uses_bounded_render_and_reuses_compatible_cache() -> None:
    source = SirilAdapter(FakeSirilHost(gradient_scene(32, 40))).load_snapshot()
    engine = PreviewOnlyEngine()
    stages: list[str] = []
    delivered = threading.Event()
    coordinator = PreviewCoordinator(
        engine,
        on_result=lambda request, result: delivered.set(),
        on_progress=lambda request, progress: stages.append(progress.stage),
    )

    coordinator.request_preview(
        source, ProcessingRecipe(params=EffectParameters(texture=20))
    )
    assert delivered.wait(10)
    delivered.clear()
    coordinator.request_preview(
        source, ProcessingRecipe(params=EffectParameters(texture=40))
    )
    assert delivered.wait(10)
    coordinator.close()

    assert len(engine.preview_calls) == 2
    assert engine.preview_calls[0][0] is None
    assert engine.preview_calls[1][0] is not None
    assert engine.preview_calls[0][1] == (0, 0, 40, 32)
    assert stages[:3] == ["queued", "rendering", "complete"]


def test_preview_coordinator_drops_stale_results() -> None:
    source = SirilAdapter(FakeSirilHost(gradient_scene(12, 14))).load_snapshot()
    delivered: list[int] = []
    coordinator = PreviewCoordinator(
        SlowEngine(),
        on_result=lambda request, result: delivered.append(request.request_id),
    )

    first = coordinator.request_preview(
        source, ProcessingRecipe(params=EffectParameters(texture=20))
    )
    second = coordinator.request_preview(
        source, ProcessingRecipe(params=EffectParameters(clarity=20))
    )
    coordinator.wait_for_idle(timeout=10)
    coordinator.close()

    assert first.request_id == 1
    assert second.request_id == 2
    assert delivered == [second.request_id]


def test_submit_apply_uses_the_worker_and_can_be_waited_on() -> None:
    coordinator = PreviewCoordinator()

    future = coordinator.submit_apply(lambda: "saved-result")

    assert future.result(timeout=10) == "saved-result"
    coordinator.close()


def test_apply_recipe_defaults_to_new_result_and_target_is_explicit(
    tmp_path: Path,
) -> None:
    original = gradient_scene(12, 14)
    host = FakeSirilHost(original)
    adapter = SirilAdapter(host)
    source = adapter.load_snapshot()
    recipe = ProcessingRecipe(params=EffectParameters(texture=15))
    destination = tmp_path / "result.fits"
    stages: list[str] = []

    saved = apply_recipe(
        adapter,
        source,
        recipe,
        filename=destination,
        on_progress=stages.append,
    )

    assert saved == destination
    assert host.set_calls == 0
    assert stages == ["rendering", "saving"]
    host2 = FakeSirilHost(original)
    adapter2 = SirilAdapter(host2)
    source2 = adapter2.load_snapshot()
    target_stages: list[str] = []
    result = apply_recipe(
        adapter2,
        source2,
        recipe,
        apply_to_target=True,
        on_progress=target_stages.append,
    )

    assert result.rgb.shape == original.shape
    assert host2.set_calls == 1
    assert target_stages == ["rendering", "applying"]


def test_apply_recipe_requires_explicit_output_path(tmp_path: Path) -> None:
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(8, 10)))
    source = adapter.load_snapshot()

    try:
        apply_recipe(adapter, source, ProcessingRecipe())
    except ValueError as error:
        assert "filename" in str(error)
    else:
        raise AssertionError("missing output path was accepted")


def test_cancelled_final_render_never_writes_to_siril() -> None:
    host = FakeSirilHost(gradient_scene(32, 40))
    adapter = SirilAdapter(host)
    source = adapter.load_snapshot()
    cancellation = CancellationToken()
    cancellation.cancel()

    with pytest.raises(ProcessingCancelled):
        apply_recipe(
            adapter,
            source,
            ProcessingRecipe(params=EffectParameters(texture=40)),
            apply_to_target=True,
            cancellation=cancellation,
        )

    assert host.set_calls == 0
