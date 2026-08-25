# Validation Strategy

## Current status

The port maintainer does not have PixInsight. Implementation therefore uses a rigorous Siril-first validation program. External PixInsight comparisons are deferred until a licensed runner is coordinated.

The first alpha was manually exercised with Siril 1.4.4 on macOS. The
project may describe that host combination as tested, but it must not claim
Siril 1.5.x, Linux, or Windows compatibility. It must also not claim
quantitative ACE parity until measured external outputs exist.

## Siril-first validation layers

1. **Tiny deterministic examples**
   - Constant, impulse, edge impulse, ramp, checkerboard, and odd-sized arrays.
   - Hand-computed expectations where practical.

2. **Slow reference implementations**
   - Clear test-only implementations of blur, resampling, morphology, mask composition, lasso rasterization, and recipe replay.
   - Optimized paths must agree with these references within operation-specific tolerances.

3. **Property tests**
   - Zero-strength operations are no-ops.
   - Finite normalized input never creates NaN or Inf.
   - Masks stay in `[0,1]`.
   - Normalized blurs and resampling preserve constants.
   - Dilation does not reduce a nonnegative mask.
   - Public core APIs do not mutate caller-owned arrays.
   - Recipe serialization is deterministic and round-trips.
   - `ace_siril.validation.compare_images` reports MAE, RMSE, max error, and
     global SSIM without adding an image-analysis dependency.

4. **Synthetic astronomical fixtures**
   - Gaussian and saturated stars, halos, gradients, controlled noise, nebular ridges, dust lanes, galaxy-like profiles, color wedges, and overlapping lassos.
   - Fixtures are generated from code and contain no third-party imagery.
   - `tests/fixtures/manifest.json` and
     `tools/validate_fixture_metrics.py` provide an executable manifest gate.

5. **Siril integration tests**
   - Pixel dtype, channel order, orientation, metadata, locking, source identity, result creation, cancellation, and error recovery.
   - Manual smoke tests cover Siril 1.4.4 and the current 1.5.x build.

6. **UI and replay tests**
   - Stale preview suppression, thread cleanup, cancellation, model binding, preview/final recipe consistency, zoom/pan, and lasso coordinate mapping.

7. **Visual QA**
   - Permission-cleared real images are inspected for ringing, grids, halos, color shifts, clipped highlights, crushed shadows, noise amplification, damaged stars, and lasso seams.

8. **Performance and memory**
   - Preview latency, cancellation latency, full-resolution time, and peak memory are measured.
   - The initial IMX571 target remains a peak resident-memory budget of 2.5 GiB;
     the current analytical full-cache projection is over that target and is
     reported as a warning in `docs/performance.md`.

## Exportable external-parity bundle

Every parity-capable case must be representable by:

- Input FITS checksum.
- Fixture generator version.
- ACE reference version.
- Complete visible and advanced parameters.
- Lasso coordinates, inversion, feathering, and pass order.
- Siril-port version and output checksum.
- Optional PixInsight version, ACE output checksum, and comparison metrics.

When a licensed PixInsight runner becomes available, the existing bundle will be run unchanged through ACE 0.9.600. Results will be recorded in `docs/external-parity-report.md`.

## Claim policy

- Passing this strategy permits a **Siril-tested** release.
- Measured PixInsight comparisons are required before using **quantitatively parity-validated**.
- Visual similarity alone is not quantitative parity.
- Tolerances may not be widened merely to make a failing comparison pass.
