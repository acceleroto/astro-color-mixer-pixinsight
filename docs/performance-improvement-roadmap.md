# ACE Performance Improvement Roadmap

## Current threading

- Qt UI runs on the main thread.
- ACE processing uses one `ThreadPoolExecutor` worker: `max_workers=1`.
- Preview and Apply share that worker.
- There is no explicit parallelism inside the engine.
- NumPy is linked against OpenBLAS, but the hot paths use
  `scipy.signal.lfilter`, `convolve1d`, NumPy cumulative sums, and array
  operations rather than typical BLAS workloads. Those filters are generally
  effectively single-threaded per call.
- The development machine reports 12 logical CPUs, but ACE is not currently
  using 12 processing threads.

Increasing `max_workers` would probably make things worse: stale preview
renders would compete for CPU and memory, especially with the roughly 3 GiB
full-resolution working-set estimate.

## Current hotspots

1. `recursive_smooth()` and its repeated forward/reverse `lfilter` passes.
2. Clarity's dual-zone processing.
3. Texture-layer construction.
4. Float64 intermediate arrays, copying, and memory bandwidth.
5. Full-resolution cache rebuilding during final Apply.

## Improvement opportunities

### 1. Optimize the recursive filters

Replace or fuse the repeated `lfilter` passes with a compiled row/column
kernel. A Numba, Cython, or C++ implementation could process rows in parallel
and reduce temporary arrays. This is likely the highest-impact option, but
requires numerical parity tests.

### 2. Parallelize independent engine stages

After luminance and saturation are computed, Texture, Clarity, and Dehaze
fields have partially independent work. Running two bounded workers could
reduce latency, but memory usage and memory-bandwidth contention need
measurement. Start with two workers rather than twelve.

### 3. Reduce float64 and temporary-array overhead

The filters intentionally use float64 accumulation for accuracy. Benchmark
selective float32 paths and fused operations against the existing reference
output. This could improve both speed and memory pressure.

### 4. Reuse source-derived maps

Cache full-source luminance/saturation and possibly reusable source pyramids.
This would especially help repeated zoom/pan previews and repeated Apply
operations.

### 5. Improve preview scheduling

During mouse dragging, render only after a short pause or on mouse release,
then render a higher-quality result. This improves responsiveness but does not
reduce the cost of an individual render.

### 6. Add tiled processing

Overlap tiling could reduce peak memory and enable parallel tiles. It is more
difficult because recursive filters and edge handling require exact
overlap/state treatment.

### 7. Add an optional Metal/GPU backend

An Apple Silicon GPU backend could provide the largest speedup, but it also
requires the most engineering and validation. It should remain optional, with
the CPU path as the numerical authority.

## Recommended sequence

1. Profile the real IMX571 image, recording stage times, resident memory, and
   actual OS thread counts.
2. Prototype a faster `recursive_smooth()` implementation.
3. Compare runtime and numerical error against the current reference.
4. Prototype bounded two-worker stage parallelism and measure memory pressure.
5. Consider source-map reuse and tiled processing.
6. Evaluate an optional Metal backend if CPU improvements are insufficient.
