"""Preview orchestration, stale-result suppression, and safe Apply actions."""

from __future__ import annotations

import threading
from collections.abc import Hashable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .core.cache import LayerCacheStore
from .core.engine import (
    AceEngine,
    CancellationToken,
    LayerCache,
    ProcessingCancelled,
    RenderResult,
)
from .models import ProcessingRecipe, SourceSnapshot
from .siril_adapter import SirilAdapter


@dataclass(frozen=True)
class ProgressEvent:
    stage: str
    completed: int
    total: int


@dataclass(frozen=True)
class PreviewRequest:
    request_id: int
    source_fingerprint: str
    recipe: ProcessingRecipe
    source_region: tuple[int, int, int, int]

    @property
    def content_key(self) -> tuple[str, str, tuple[int, int, int, int]]:
        """Identify the rendered content independently of Before/After view."""

        return self.source_fingerprint, self.recipe.to_json(), self.source_region


@dataclass(frozen=True)
class PreviewDisplayState:
    """State identity for the currently desired preview display."""

    source_fingerprint: str
    recipe_key: str
    source_region: tuple[int, int, int, int]
    show_before: bool = False

    @classmethod
    def from_request(
        cls, request: PreviewRequest, *, show_before: bool = False
    ) -> PreviewDisplayState:
        return cls(
            source_fingerprint=request.source_fingerprint,
            recipe_key=request.recipe.to_json(),
            source_region=request.source_region,
            show_before=show_before,
        )

    @property
    def content_key(self) -> tuple[str, str, tuple[int, int, int, int]]:
        """Identify the source, recipe, and region behind a display."""

        return self.source_fingerprint, self.recipe_key, self.source_region

    @property
    def display_key(self) -> tuple[str, str, tuple[int, int, int, int], bool]:
        """Include the Before/After view in the display identity."""

        return (*self.content_key, self.show_before)

    def with_before(self, show_before: bool) -> PreviewDisplayState:
        return type(self)(
            source_fingerprint=self.source_fingerprint,
            recipe_key=self.recipe_key,
            source_region=self.source_region,
            show_before=bool(show_before),
        )


PreviewCallback = Callable[[PreviewRequest, RenderResult], None]
ErrorCallback = Callable[[PreviewRequest, BaseException], None]
ProgressCallback = Callable[[PreviewRequest, ProgressEvent], None]


class PreviewCoordinator:
    """Single-flight worker coordinator for responsive Qt or headless clients."""

    def __init__(
        self,
        engine: AceEngine | None = None,
        *,
        preview_max_edge: int = 900,
        on_result: PreviewCallback | None = None,
        on_error: ErrorCallback | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> None:
        if preview_max_edge < 1:
            raise ValueError("preview_max_edge must be positive")
        self.engine = engine or AceEngine()
        self.preview_max_edge = int(preview_max_edge)
        self.on_result = on_result
        self.on_error = on_error
        self.on_progress = on_progress
        self._executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="ace-preview"
        )
        self._lock = threading.RLock()
        self._next_request_id = 0
        self._current_request_id = 0
        self._token: CancellationToken | None = None
        self._future: Future[Any] | None = None
        self._preview_cache = LayerCacheStore()
        self._closed = False

    def request_preview(
        self,
        source: SourceSnapshot,
        recipe: ProcessingRecipe,
        source_region: tuple[int, int, int, int] | None = None,
    ) -> PreviewRequest:
        with self._lock:
            if self._closed:
                raise RuntimeError("preview coordinator is closed")
            if self._token is not None:
                self._token.cancel()
            self._next_request_id += 1
            normalized_region = self._normalize_source_region(source, source_region)
            request = PreviewRequest(
                request_id=self._next_request_id,
                source_fingerprint=source.fingerprint,
                recipe=recipe,
                source_region=normalized_region,
            )
            self._current_request_id = request.request_id
            token = CancellationToken()
            self._token = token
            cache_key = self._preview_cache_key(source, recipe, normalized_region)
            cached = (
                self._preview_cache.get(cache_key) if cache_key is not None else None
            )
            if self.on_progress is not None:
                self.on_progress(request, ProgressEvent("queued", 0, 1))
            future = self._executor.submit(
                self._render_preview,
                request,
                source,
                recipe,
                token,
                cached,
                normalized_region,
            )
            self._future = future
            future.add_done_callback(
                lambda completed: self._finish(request, completed, cache_key)
            )
            return request

    def _render_preview(
        self,
        request: PreviewRequest,
        source: SourceSnapshot,
        recipe: ProcessingRecipe,
        token: CancellationToken,
        cached: LayerCache | None,
        source_region: tuple[int, int, int, int],
    ) -> RenderResult:
        if self.on_progress is not None:
            self.on_progress(request, ProgressEvent("rendering", 0, 1))
        preview_renderer = getattr(self.engine, "render_preview_recipe", None)
        if callable(preview_renderer):
            return preview_renderer(
                source,
                recipe,
                max_edge=self.preview_max_edge,
                cache=cached,
                source_region=source_region,
                cancellation=token,
            )
        return self.engine.render_recipe(source, recipe, cancellation=token)

    def _preview_cache_key(
        self,
        source: SourceSnapshot,
        recipe: ProcessingRecipe,
        source_region: tuple[int, int, int, int] | None = None,
    ) -> Hashable | None:
        if recipe.local_passes:
            return None
        region = self._normalize_source_region(source, source_region)
        _, _, width, height = region
        longest = max(width, height)
        scale = (
            1.0 if longest <= self.preview_max_edge else self.preview_max_edge / longest
        )
        preview_width = max(1, round(width * scale))
        preview_height = max(1, round(height * scale))
        return (
            "preview",
            source.fingerprint,
            region,
            preview_width,
            preview_height,
            round(scale, 6),
            recipe.params.texture_mode,
            recipe.params.clarity_mode,
            recipe.params.dehaze_mode,
            recipe.params.clarity != 0,
            recipe.advanced,
            recipe.protection,
        )

    @staticmethod
    def _normalize_source_region(
        source: SourceSnapshot,
        source_region: tuple[int, int, int, int] | None,
    ) -> tuple[int, int, int, int]:
        source_height, source_width, _ = source.rgb.shape
        if source_region is None:
            return 0, 0, source_width, source_height
        if len(source_region) != 4:
            raise ValueError("source_region must contain x, y, width, and height")
        x, y, width, height = (int(value) for value in source_region)
        if (
            width < 1
            or height < 1
            or x < 0
            or y < 0
            or x + width > source_width
            or y + height > source_height
        ):
            raise ValueError("source_region must fit within the source image")
        return x, y, width, height

    def cancel(self) -> None:
        with self._lock:
            if self._token is not None:
                self._token.cancel()
            self._current_request_id += 1

    def is_current(self, request: PreviewRequest) -> bool:
        """Return whether a request may still update a client display."""

        with self._lock:
            return not self._closed and request.request_id == self._current_request_id

    def submit_apply(self, operation: Callable[[], object]) -> Future[object]:
        """Run a final Apply operation on the preview worker."""

        with self._lock:
            if self._closed:
                raise RuntimeError("preview coordinator is closed")
            if self._token is not None:
                self._token.cancel()
            self._current_request_id += 1
            future = self._executor.submit(operation)
            self._future = future
            return future

    def wait_for_idle(self, timeout: float | None = None) -> None:
        future = self._future
        if future is None:
            return
        try:
            future.result(timeout=timeout)
        except ProcessingCancelled:
            return

    def close(self, *, wait: bool = True) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self._token is not None:
                self._token.cancel()
            self._current_request_id += 1
        self._executor.shutdown(wait=wait, cancel_futures=True)
        self._preview_cache.dispose()

    def _finish(
        self,
        request: PreviewRequest,
        future: Future[RenderResult],
        cache_key: Hashable | None,
    ) -> None:
        try:
            result = future.result()
        except BaseException as error:
            with self._lock:
                current = (
                    not self._closed and request.request_id == self._current_request_id
                )
            if current and not isinstance(error, ProcessingCancelled) and self.on_error:
                self.on_error(request, error)
            return
        with self._lock:
            if cache_key is not None and request.recipe.params.has_effect:
                self._preview_cache.put(cache_key, result.cache)
            current = (
                not self._closed and request.request_id == self._current_request_id
            )
        if not current:
            return
        if self.on_progress is not None:
            self.on_progress(request, ProgressEvent("complete", 1, 1))
        if self.on_result is not None:
            self.on_result(request, result)


def apply_recipe(
    adapter: SirilAdapter,
    source: SourceSnapshot,
    recipe: ProcessingRecipe,
    *,
    filename: str | Path | None = None,
    apply_to_target: bool = False,
    engine: AceEngine | None = None,
    cancellation: CancellationToken | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> RenderResult | Path:
    """Apply a recipe without silently replacing the source."""

    if not apply_to_target and filename is None:
        raise ValueError("filename is required when creating a new result")
    renderer = engine or AceEngine()
    if on_progress is not None:
        on_progress("rendering")
    result = renderer.render_recipe(
        source,
        recipe,
        cancellation=cancellation,
    )
    if apply_to_target:
        if on_progress is not None:
            on_progress("applying")
        adapter.apply_to_target(source, result.rgb)
        return result
    if on_progress is not None:
        on_progress("saving")
    return adapter.save_as_new_result(source, result.rgb, filename)  # type: ignore[arg-type]


__all__ = [
    "PreviewCoordinator",
    "PreviewDisplayState",
    "PreviewRequest",
    "ProgressEvent",
    "apply_recipe",
]
