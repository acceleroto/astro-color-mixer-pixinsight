# Pinned ACE Reference: 0.9.600

The current Siril port targets Astro Contrast Enhancer 0.9.600. Upstream
changes were reviewed as a dedicated migration from the historical 0.9.598
reference.

## Provenance

- Package: `updates/AstroContrastEnhancer-0.9.600.zip`
- Release date: 2026-08-02
- Upstream repository: <https://github.com/cosgrovescosmos/astro-color-mixer-pixinsight>
- Port fork: <https://github.com/acceleroto/astro-color-mixer-pixinsight>
- Release commit: `def5243c8f57d49fd43de8f124951b3651a8a94e`
- Preceding interface package: `updates/AstroContrastEnhancer-0.9.599.zip`
- Preceding interface commit: `8351b95e1294c2d4f224712164d4cf1e3b175819`
- Preceding package SHA-1:
  `bc8f3e90d7a3870e2d9bb8b8b1bb80e70d504a53`
- Preceding package SHA-256:
  `d51f4e0a867938a3a9e41390b596f198dc757af29a16f1244cc60f1a22bee062`
- License commit: `507e1aff86654e0a6fae2a7d0c355b53de292afa`
- Package SHA-1: `5c188b2f10d9812e4cac1f1f0602e950bf11e8ba`
- Package SHA-256: `25f7dbff62ee9f2b37ce9e9fd5567d86302fdcf0ee43a8e460fee49d0fc7b57e`
- Verified locally: 2026-08-24

## Reviewed behavior changes

- ACE 0.9.599 hides the unintended advanced Texture model selector. The
  product Texture algorithm is unchanged.
- ACE 0.9.600 fixes low-zoom preview refresh and Before/After state handling
  after rapid queued slider changes. Numerical processing and PixInsight
  package paths are unchanged.

The port retains the historical 0.9.598 package and parity manifest so
earlier source-guided work remains reproducible. No quantitative PixInsight
parity claim is made until the versioned external fixture bundle is run by a
licensed external runner.

The affected regression coverage is in
`tests/integration/test_qt_ui.py` and
`tests/integration/test_workflow.py`.

## Working-copy policy

The licensed upstream source and release archives remain in repository
history. Extracted working copies, externally generated PixInsight outputs,
local FITS images, and bulky diagnostics belong under gitignored
`reference-private/` or test-output directories.
