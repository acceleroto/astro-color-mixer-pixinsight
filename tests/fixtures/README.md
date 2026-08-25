# Test Fixtures

Fixtures are generated deterministically from code unless an image is explicitly documented as permission-cleared.

## Required synthetic set

- Constant black, gray, and white RGB images.
- Horizontal, vertical, and radial gradients.
- Center and border impulses.
- Line grids and checkerboards.
- Gaussian stars at multiple widths and intensities.
- Saturated stars with broad halos.
- Smooth backgrounds with seeded Gaussian and Poisson-like noise.
- Synthetic nebular ridges and dust lanes.
- Galaxy-like radial profiles with bright compact cores.
- Color wedges and saturated colored structures.
- Convex, concave, boundary-crossing, inverted, and overlapping lasso polygons.
- Odd dimensions and one-pixel dimensions for primitive tests.
- Generated 6248 × 4176 RGB memory/performance image.

## Reproducibility

Every generated fixture records:

- Generator schema version.
- Random seed, when applicable.
- Dimensions and dtype.
- Normalized-value range.
- Generation parameters.
- SHA-256 checksum.

Generated binary fixtures belong in `tests/fixtures/generated/` and are gitignored by default. Small fixtures may be committed later when their size and licensing are reviewed.

Permission-cleared real images and externally generated outputs belong in `tests/fixtures/external/` and remain gitignored unless redistribution rights are documented.

## External PixInsight handoff

The same input FITS files and manifests used by Siril must be suitable for later execution through ACE 0.9.600 by a licensed external runner. Do not alter a fixture after external output has been requested; create a new manifest version instead.
