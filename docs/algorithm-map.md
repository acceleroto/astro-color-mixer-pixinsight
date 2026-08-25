# ACE 0.9.600 production algorithm map

This document maps the pinned ACE source to the Python port. It is deliberately
source-oriented: a path is not considered implemented until its source range,
constants, numerical contract, and focused tests are recorded here. The
current pinned artifact is `updates/AstroContrastEnhancer-0.9.600.zip` at ACE
0.9.600. The numerical source ranges below use the reviewed 0.9.598
extraction as a stable algorithm baseline because 0.9.599 and 0.9.600 add
only the documented UI and preview-state behavior.

## Reference and numerical conventions

| Concern | ACE source evidence | Port destination |
| --- | --- | --- |
| Version and visible contract | `AstroContrastEnhancer.js:1-15, 26-43` | `ace_siril.version`, package metadata, release docs |
| RGB input and interleaved source snapshot | `1398-1425` | `ace_siril.siril_adapter`, `core.arrays` |
| Luminance coefficients | `1997-2007` | `core.color.luminance_from_rgb` |
| Core array writes | `1409-1422`, `1557-1561`, `1892-1907` | native-endian `float32`, caller-owned input is never mutated |
| Floating-point policy | `1409-1416`, `2166`, `2257`, `2275-2276` | `float32` maps; `float64` only for accumulation where the source does so |
| Epsilon and clipping | `193`, `2688-2701`, `6360-6368` | `core.arrays`, `core.color`, engine output validation |
| Edge extension | `2157-2163`, `2167-2181`, `2283-2297`, `2817-2824` | edge-replicated filters and morphology |
| Radius rounding | `2146-2148`, `2186-2191`, `2237-2251`, `2806-2808` | `round` then clamp to at least one pixel |
| RGB reconstruction | `5997-6002`, `6358-6368`, `6806-6811` | luminance-ratio recombination with ratio limits `0.45..2.2` |

## Active parameters and modes

The UI defaults are declared at `88-120`, `193-291`, `515-586`,
`7212-7249`, and normalized by `7333-7450`, `8065-8171`, and `8405-8453`.

### Global controls

- Texture: `-100..100`, amount `2.15`, base radius `3`, default mode
  `texture_hybrid_light_fast_test`.
- Clarity: `-150..150`, amount `1.20`, base radius `12`, default mode
  `dualzone_highend_1p50`, default response `balanced`.
- Dehaze: `-100..100`, amount `0.60`, slider gamma `1.28`, base veil radius
  `88`, default app mode `dehaze_protected_tone_color`; the user-facing
  advanced veil size defaults to `100` and the production veil radius is
  `120` in the veil cache.

The source routing sets (available only through debug or advanced controls in
the current product UI) are:

- Texture: `texture_hybrid_light_fast_test`,
  `texture_hybrid_light_fast_dog_source`,
  `texture_hybrid_light_fast_smooth_dog_light`,
  `texture_hybrid_light_fast_smooth_dog_source`,
  `texture_hybrid_light_fast_smooth_dog_strong`, and
  `texture_current` (`7895-7904`).
- Clarity: `dualzone_highend_1p50`, `product_punch`,
  `classic_high_pass`, and `v4` (`8231-8238`).
- Dehaze: `dehaze_current_ace`, `dehaze_current_gain_match`,
  `dehaze_tone_color_combo`, `dehaze_protected_tone_color`,
  `dehaze_color_separation`, and `dehaze_tone_redistribution`
  (`8079-8087`).

Debug-only and archived comparison modes remain listed in the source map but
are not silently substituted for production modes. Their IDs and routing are
recorded at `7333-7424`, `7465-7527`, `7794-7892`, and `8132-8305`.
The normal port UI keeps these algorithm selectors internal, matching the
0.9.599 visibility fix, while retaining the IDs for recipe compatibility,
engine tests, and later advanced UI work.

### Advanced and protection controls

All advanced values are percentages constrained to `50..150`, with defaults
of `100`: texture/clarity scale, clarity response, dehaze veil size and
strength, highlight/compact protection, veil confidence, color restore, haze
add-back, sky protection, dark-patch guard, star and halo protection,
protection softness, and overall protection (`7232-7267`, `8405-8439`).

The protection option contract is copied at `8455-8463`:

- protect sky and prevent dark patches default to enabled;
- input type is `stars` or `starless`;
- star and halo protection default to enabled when stars are present;
- a local pass carries its own options and advanced values.

## Production call paths

### Layer cache and shared primitives

`MultiScaleContrastEngine.buildLayerCache` (`3556-3991`) is the shared
preview/final preparation path:

1. Extract luminance and saturation.
2. Compute texture fine and band blurs, clarity blurs, and the legacy dehaze
   layer using the scale-dependent radii at `3571-3584`.
3. Build the primary texture, clarity, dehaze, structure-seed, local-floor,
   confidence, and allowed-weight maps (`3644-3770`, `3832-3922`).
4. Build the DoG/tensor hybrid only when the requested production mode needs
   it (`3822-3824`, helper range `2435-2685`).
5. Keep the cache keyed by dimensions, sample scale, advanced values, mode
   requirements, and source identity in the Python implementation.

The default primary Texture layer is:

```text
fine_edge = (L - texture_fine_blur) * 2.40
scale_band = (texture_fine_blur - texture_band_blur) * 1.34
raw = fine_edge + scale_band * 0.26
layer = 0.145 * tanh(raw / 0.145)
```

This is the source formula at `3673-3678`. The default fast-hybrid path then
uses the helper layers and hygiene gates at `2435-2685` and `7853-7892`.

### Filters, resampling, and morphology

- Box blur with edge replication: `2146-2184`.
- Recursive soft-scale blur: `2186-2240`.
- Gaussian kernel and isotropic blur: `2254-2303`.
- Average/max block downsampling: `2009-2065`.
- Endpoint-aligned bilinear upsampling: `2067-2091`.
- Disk dilation and disk blur: `2779-2831`.
- Square/fast dilation: `2744-2777`.
- Signed soft limits and soft knees: `2688-2712`.

Python implementations belong in `core/filters.py`, `core/resampling.py`, and
`core/morphology.py`. Each must have a slow tiny-array reference test before
optimization.

### Star and halo protection

The production protection path is `3140-3314`:

1. Compare compact and signal-scale disk/box blurs.
2. Derive statistical compactness, peak, brightness, and saturation scores.
3. Grow and blur the core and halo masks.
4. Compose protection using star/halo strengths, softness, and overall
   strength.
5. Return a protection mask and an allowed weight with a floor of `0.04`.

`PreviewProcessor.getStarProtectionMaps` (`6876-6934`) owns the cache key and
selects the fast/full-resolution path. Python ownership belongs in
`core/protection.py` and `core/cache.py`; the adapter must not own numerical
maps.

### Texture

The active Texture routing is:

- primary layer and default hybrid cache: `3556-3991`,
  `2435-2685`;
- mode normalization and strength multipliers: `7333-7463`;
- artifact-safe, compact-bright, grid-guard, and SignalFix families:
  `7465-7505`;
- DoG/tensor hybrid families: `7507-7571`;
- product-map/hygiene modes: `7573-7792`;
- final layer selection and mode-specific hygiene: `7794-7892`;
- fast Texture-only apply path: `5941-6008`.

The texture-only path applies the signed luminance delta, then preserves
color by multiplying all RGB channels by the bounded luminance ratio. It is
the first vertical-slice engine path and must be tested against the general
engine path.

### Clarity

The production Clarity dispatch is in `6010-6116`.

- Classic high pass: `5784-5814`.
- Product Punch: `5816-5845`.
- V2 anti-glow/depth: `4124-4305`.
- V3 variants: `4306-4536`.
- V4 and feature-fit gates: `4537-5106`.
- Dual-zone active modes and weighted correction: `5107-5574`.
- Final operation ordering and protection blending: `6441-6870`.

The default mode is the dual-zone high-end path. Negative clarity uses the
mode-safe paths selected by the same dispatcher; it must not be replaced by
a generic unsharp mask.

### Dehaze

`ensureDehazeVeilCache` (`3993-4122`) cleans compact/highlight regions,
downsamples for the broad veil, performs two box-blur passes, upsamples, and
builds veil confidence/excess fields.

The apply loop (`6211-6431` and `6577-6686`) implements:

- positive broad contrast restoration and black set;
- highlight shoulder and no-lift protection;
- confidence/compact/highlight weighting;
- selectable tone/color application modes;
- color restoration with channel-headroom limits;
- negative haze add-back and chroma veil.

Python destination: `core/dehaze.py`, with composition delegated to
`core/engine.py`.

### Lasso and local passes

Lasso rasterization and feathering are source-defined at `2833-2960`, and
point cleanup/finalization is `2962-3129`. A pixel tests its center
(`x + 0.5`, `y + 0.5`), uses even-odd polygon inclusion, converts feather
pixels to a rounded source-space radius, and inverts after rasterization.

Recipe copying and version ownership are at `8466-8484`. The Python engine
must apply the global result first and replay committed local passes in order;
each pass carries immutable parameters, advanced values, protection options,
lasso geometry, feather, inversion, and `ace_reference_version`.

### Preview and final replay

`PreviewProcessor.processPreview` (`6936` onward) builds/reuses layer and
star-protection caches and calls `MultiScaleContrastEngine.apply`. The source
documentation at `979-980`, `1089-1091`, and `1091` explicitly requires
final output to rebuild from the original full-resolution source rather than
using preview pixels.

The Python state machine therefore has separate immutable source, desired
display, working render, preview cache, request ID, and full-replay ownership.
`PreviewDisplayState` keys the source fingerprint, recipe, visible region, and
Before/After view. Stale queued results may be discarded, and the source view
can refresh immediately without scheduling another render; final replay must
never depend on a preview buffer.

## State ownership and host boundary

- Source pixels and source identity belong to `SourceSnapshot`.
- Recipes and local passes belong to immutable `ProcessingRecipe`.
- Numerical layers belong to a keyed `LayerCache`; cache entries are
  disposable and never serialized into a recipe.
- Preview request IDs and cancellation tokens belong to the application/UI
  worker layer.
- Siril locks are held only while reading or writing host-owned data.
- Result creation defaults to a new FITS/result file; in-place writes require
  identity revalidation under the write lock.

## Required tests by source path

- `tests/unit/test_arrays_color.py`: shape, dtype, finite/range, ownership,
  coefficients, ratio limits, zero-luminance
  behavior, exact zero recipe.
- `tests/unit/test_filters_resampling.py`: edge-replicated box/recursive/Gaussian
  references, constants, impulses, ramps, and radius rounding.
- `tests/unit/test_filters_resampling.py`: block alignment, odd sizes, constant
  preservation, endpoint bilinear interpolation, square/disk dilation, and
  disk blur.
- `tests/unit/test_protection.py`: isolated stars, halos, gradients, and
  protection toggles.
- `tests/unit/test_texture.py`: default layer formula, mode routing,
  positive/negative strength, and fast/general equivalence.
- `tests/unit/test_clarity.py`: default dual-zone, classic, product punch,
  negative clarity, highlight/anti-glow guards.
- `tests/unit/test_dehaze.py`: veil confidence, positive/negative modes,
  black/highlight behavior, finite output.
- `tests/unit/test_models_lasso.py`: center sampling, feather, inversion, crop,
  edge crossing, and cleanup.
- `tests/unit/test_recipe_io.py`: immutable JSON round trips and unknown
  schema/reference versions.
- `tests/unit/test_engine.py`: order, protection blending, RGB
  reconstruction, no-op, and global/local replay.
- `tests/integration/test_siril_adapter.py`: host layout and lock lifetime.
- `tests/integration/test_source_change_safety.py`: identity/fingerprint
  revalidation, cancellation, atomic result cleanup.
- `tests/integration/test_preview_final_consistency.py`: same recipe
  semantics with independent full-resolution replay.

## Scope status

The pinned source contains extensive diagnostic, archived, and comparison
helpers. They remain documented for traceability, but the 1.0 port must
implement every active user-visible selector and the production dispatch
listed above before claiming feature completeness. No quantitative PixInsight
parity claim is permitted until the versioned external fixtures are executed.
