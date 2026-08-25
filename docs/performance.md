# Memory and performance gate

## IMX571 projection

The reference IMX571 dimensions used by this project are `6252 x 4176`
(26.1 megapixels). One `float32` scalar map at that size is about 99.6 MiB;
the immutable three-channel source is about 298.7 MiB.

The full engine cache uses multiple Texture, Clarity, Dehaze, protection, and
temporary maps. The executable estimate is available through
`ace_siril.performance.estimate_memory_budget`. Its conservative default of
22 retained maps and six temporary maps remains a budget warning and an
upper-bound estimate; final renders now construct only the selected Texture
family and only the Clarity fields required by the active mode. Interactive
previews use a bounded longest-edge target of 900 pixels, so slider changes do
not rebuild the full IMX571 working set.

## Lifecycle decisions

- The Siril lock is released immediately after `SourceSnapshot` creation.
- Preview buffers are downsampled and disposable; final replay starts from the
  immutable full-resolution source.
- `LayerCacheStore` is bounded and has explicit `clear()`/`dispose()` methods;
  the preview coordinator reuses only compatible reduced-resolution entries.
- Cache entries contain no source identity beyond their key and are never
  serialized into recipes.
- Cancellation checkpoints occur before and between major numerical stages.
- The cache build is CPU-authoritative and correctness-first. A full-size
  IMX571 run is not claimed until a real host profile confirms resident memory
  and completion time.

Exact-overlap tiling and aggressive buffer reuse are intentionally not enabled
yet: they require slow-reference equivalence tests for every edge-replicated
filter and morphology path. The remaining larger optimization is overlap
tiling, which should be added only with reference-equivalence tests.

## Local evidence

The local automated suite exercises the vertical slice on deterministic
32–128 pixel scenes and checks finite normalized output, cache reuse, source
ownership, cancellation, and no-op behavior. The local environment does not
contain Siril or `sirilpy`, so no IMX571 host profile or real Siril memory
measurement is available. A repeatable 64x64 local profile completed in
approximately 0.04 seconds with a `tracemalloc` peak of 1.3 MiB; that
small-scene result must not be extrapolated as a host guarantee. The
analytical IMX571 estimate is approximately 3.0 GiB and remains a release-gate
warning.
