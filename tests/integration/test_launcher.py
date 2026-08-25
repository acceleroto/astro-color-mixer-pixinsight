from __future__ import annotations

from typing import Any

from ace_siril import launcher
from ace_siril.siril_adapter import OutOfRangeHostImageError


class RetryAdapter:
    def __init__(self, source: Any) -> None:
        self.source = source
        self.calls: list[dict[str, Any]] = []

    def load_snapshot(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if len(self.calls) == 1:
            raise OutOfRangeHostImageError(-2.0, 4.0)
        return self.source


def test_launcher_retries_with_rescaling_only_after_confirmation(monkeypatch) -> None:
    source = object()
    adapter = RetryAdapter(source)
    monkeypatch.setattr(
        launcher.SirilAdapter,
        "connect",
        staticmethod(lambda: adapter),
    )
    monkeypatch.setattr(launcher, "_confirm_float_rescale", lambda error: True)
    monkeypatch.setattr(
        launcher,
        "run_window",
        lambda received_adapter, received_source: (
            received_adapter is adapter and received_source is source
        ),
    )

    assert launcher.main() is True
    assert adapter.calls == [{}, {"float_normalization": "rescale"}]
