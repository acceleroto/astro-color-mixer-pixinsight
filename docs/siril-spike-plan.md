# Siril Integration Spike Plan

Complete these spikes before translating the full ACE numerical engine. Each spike must leave a small automated contract test plus tested-version notes.

## Supported baseline

- Python 3.9+
- Siril 1.4.4
- Current Siril 1.5.x development/release build used for compatibility testing
- Current compatible `sirilpy`, with explicit feature/version checks
- PyQt6 installed through `sirilpy.ensure_installed()`
- Independent GitHub distribution rather than Siril's official open-source script repository

Use lower-bound dependency constraints only in Siril's shared virtual environment.

## Spike 1: Pixel round trip

Prove and document:

- Siril's array shape and channel axis.
- RGB channel order and vertical orientation.
- `uint16` and `float32` behavior.
- Normalized range handling.
- Read-only source snapshot creation.
- Exact no-op round trip where Siril permits it.

Exit evidence:

- Fake-adapter tests.
- One manual Siril 1.4.4 result.
- One current 1.5.x result.
- Recorded Siril and `sirilpy` versions.

## Spike 2: Locking and source identity

Prove and document:

- `image_lock()` is held only while reading or modifying Siril-owned image data.
- Long-running preview work operates on an immutable local snapshot without holding Siril's processing lock.
- Filename, dimensions, channel layout, metadata, and a lightweight fingerprint detect source replacement.
- Unsafe in-place writes are rejected.

## Spike 3: New-result workflow

Evaluate the supported Siril mechanisms for:

- Saving processed `float32` data with metadata using `save_image_file()`.
- Atomically creating a temporary or final FITS result.
- Loading the result as a new Siril image without overwriting the source.
- Cleaning temporary files after success, cancellation, and failure.

The default Apply action must create a new result. Apply-to-target remains optional and requires successful revalidation plus explicit user choice.

## Spike 4: Qt lifecycle

Prove and document:

- QApplication ownership when launched from Siril.
- Main-thread-only widget updates.
- Worker thread startup, cancellation, exception propagation, and cleanup.
- Debounced preview requests and stale-result suppression.
- Safe close while preview or full-resolution processing is active.

## Spike 5: Dependencies and packaging

Prove and document:

- `ensure_installed()` behavior for PyQt6, SciPy, Pillow, Astropy, pytest-only tooling, and any optional package.
- Clean installation on macOS, Windows, and Linux.
- A launcher that reliably locates the multi-file Python package.
- Deterministic independently distributed artifacts with checksums.
- Helpful errors for unsupported Siril, `sirilpy`, Python, image, or dependency versions.

## Decision log

Any spike that requires raising minimum Siril above 1.4.4, changing Python above 3.9, abandoning the multi-file package, or weakening source-safety behavior must be documented and approved before engine work proceeds.

## Current evidence status

The automated fake-host contracts for pixel ownership, layout conversion,
lock lifetime, source revalidation, cancellation, and atomic new-result
cleanup are implemented in `tests/integration/test_siril_adapter.py` and the
engine workflow tests. The local environment currently has Python 3.9.6,
NumPy 1.26.4, SciPy 1.13.1, and PyQt6, but it has neither `sirilpy` nor a
Siril executable. Consequently, the Siril 1.4.4 and 1.5.x manual exits,
`ensure_installed()` behavior, and real host pixel-layout evidence remain
deferred. See `docs/siril-installation.md` and
`docs/siril-development.md`; no real-Siril or PixInsight result is claimed.
