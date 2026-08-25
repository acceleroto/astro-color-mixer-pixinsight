# Siril development and host-contract notes

## Host boundary

`ace_siril.siril_adapter.SirilAdapter` owns the boundary between Siril and
the CPU engine:

- `image_lock()` surrounds only host pixel reads and writes.
- `get_image_pixeldata()` is converted to canonical `HWC`, RGB, top-left,
  normalized `float32` data while the lock is held; unsigned integer host
  data is scaled by its dtype maximum. Finite floating-point data outside
  `[0, 1]` remains strict by default.
- When the launcher detects out-of-range floating-point data, it shows the
  observed minimum and maximum and asks for confirmation before rescaling a
  private in-memory copy. The active Siril image is not changed, and the
  approved normalization policy is reused during source revalidation.
- `SourceSnapshot` owns a read-only copy and a SHA-256 pixel fingerprint.
- Preview and final processing run after the lock has been released.
- Interactive previews are reduced to a bounded longest edge and may reuse
  only a source/mode/scale-compatible disposable layer cache; final replay
  always starts from the full-resolution snapshot.
- New-result save is the default. The active FITS header is retrieved under
  the host lock, source identity is revalidated there, and the result is
  saved outside the lock with a valid FITS suffix.
- In-place Apply revalidates the source, calls Siril's `undo_save_state()`
  while holding the image lock, and only then calls `set_image_pixeldata()`.
  This creates the checkpoint used by Siril's Undo button; Apply fails without
  writing if Siril rejects or lacks undo-state support.
- The adapter checks Siril's save result and the physical output path, then
  atomically renames the temporary FITS file. Partial and extension-adjusted
  output files are removed after success or failure.

The adapter defaults to Siril's documented NumPy representation,
`CHW` (`channels, height, width`), and the real `SirilAdapter.connect()` path
accounts for Siril's bottom-up pixel buffer by converting it to canonical
top-left coordinates. Direct adapter construction still accepts configurable
`HWC`/`CHW`, channel order, and vertical origin for contract tests and other
hosts.

## Tested and deferred versions

| Environment | Status | Evidence |
| --- | --- | --- |
| Python 3.9.6, NumPy 1.26.4, SciPy 1.13.1 | automated | local unit/integration suite |
| Siril 1.4.4 | manual smoke-tested | maintainer test on macOS for alpha.1 |
| Selected Siril 1.5.x build | deferred | no compatibility test for alpha.1 |
| PixInsight / ACE reference output | deferred | no PixInsight environment or licensed external fixture |

The `FakeSirilHost` tests are contract tests, not substitutes for manual
Siril evidence. They prove lock lifetime, layout conversion, source-change
rejection, safe new-result behavior, and cleanup semantics.

## Qt lifecycle

Qt widgets must be created on the main thread. Numerical work belongs in a
worker owned by `PreviewCoordinator`; workers operate on immutable snapshots,
poll `CancellationToken`, report queued/rendering/completed progress, and
deliver results only when their request ID and `PreviewDisplayState` are still
current. The display state separates the desired recipe/region from the
working render and treats Before/After as a display-only transition. This
allows a source frame to refresh immediately without launching duplicate
render work. Apply operations use the same worker so the Qt event loop remains
responsive; Apply reports full-resolution rendering separately from FITS
writing. Closing the window cancels the active request and waits for the worker
pool before releasing the adapter.

The host integration must not retain a Siril lock during preview rendering or
while waiting for a worker. A future manual spike must also record whether
Siril already owns a `QApplication` before creating the ACE window.

## Dependency and packaging gate

The package metadata intentionally keeps `sirilpy` out of normal dependency
resolution because it is provided by the host. The launcher records the
behavior of `ensure_installed()` for the runtime dependencies it uses:
SciPy, PyQt6, and Pillow. Astropy remains development-only.

Alpha release text may say that the package was manually tested with Siril
1.4.4 on macOS. It must not claim Siril 1.5.x, Linux, or Windows
compatibility, and it must not claim quantitative PixInsight parity.
