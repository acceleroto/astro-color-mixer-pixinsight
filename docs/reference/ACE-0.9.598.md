# Historical ACE Reference: 0.9.598

The initial Siril port targeted Astro Contrast Enhancer 0.9.598. This
historical artifact remains available for reproducibility; the current port
reference is ACE 0.9.600.

## Provenance

- Package: `updates/AstroContrastEnhancer-0.9.598.zip`
- Release date: 2026-08-02
- Upstream repository: <https://github.com/cosgrovescosmos/astro-color-mixer-pixinsight>
- Port fork: <https://github.com/acceleroto/astro-color-mixer-pixinsight>
- Pinned release commit: `a72e4a652b932891e7debde3960b2d802c191997`
- License commit: `507e1aff86654e0a6fae2a7d0c355b53de292afa`
- Package SHA-1: `7840c01253cd744fca8ce10bf0300e403720ac92`
- Package SHA-256: `01dfe095cbdec10c4d79482cab32d79649c874a7e3f595ac1b942f3f065da0b2`
- Verified locally: 2026-08-02

Both `origin/main` and `upstream/main` resolved to the pinned release commit when the workspace was initialized.

## Update policy

1. Keep `main` as an upstream mirror and develop the port on `siril-port`.
2. Monitor upstream beta fixes, especially state-machine changes.
3. Review each candidate update separately.
4. Record its package hashes, commit, behavior changes, and affected tests.
5. Update `ace_reference_version` only in a dedicated migration.
6. Never regenerate expected results under a new upstream version without review.

## Reviewed later upstream releases

The upstream `main` branch later added two ACE packages:

- ACE 0.9.599 at commit
  `8351b95e1294c2d4f224712164d4cf1e3b175819` hides an unintended advanced
  Texture selector; the product Texture algorithm is unchanged. Its package
  SHA-1 is `bc8f3e90d7a3870e2d9bb8b8b1bb80e70d504a53` and SHA-256 is
  `d51f4e0a867938a3a9e41390b596f198dc757af29a16f1244cc60f1a22bee062`.
- ACE 0.9.600 at commit
  `def5243c8f57d49fd43de8f124951b3651a8a94e` fixes low-zoom preview refresh
  and Before/After state handling after queued slider changes; numerical
  processing and package paths are unchanged. Its package SHA-1 is
  `5c188b2f10d9812e4cac1f1f0602e950bf11e8ba` and SHA-256 is
  `25f7dbff62ee9f2b37ce9e9fd5567d86302fdcf0ee43a8e460fee49d0fc7b57e`.

These behavioral fixes were reviewed before the port migrated its current
reference to 0.9.600. The 0.9.598 package and parity manifest remain
unchanged historical inputs.

## Working-copy policy

The licensed upstream source and release archive remain in repository history. Extracted working copies, externally generated PixInsight outputs, local FITS images, and bulky diagnostics belong under gitignored `reference-private/` or test-output directories.
