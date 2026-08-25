# External PixInsight Parity Report

Status: **Deferred — no licensed PixInsight runner is currently available to the port maintainer.**

The implementation is validated first in Siril according to [validation-strategy.md](validation-strategy.md). This report will be populated later using the unchanged, versioned fixture and recipe bundle recorded in `tests/parity/manifests/ace-0.9.600.json`.

Until measured results are added here, the project may not claim
**quantitatively parity-validated**. The current manual host status remains
limited to **Siril 1.4.4 on macOS** for alpha.1. No Siril 1.5.x, Linux, or
Windows compatibility claim is made.

Future results must record:

- PixInsight version.
- ACE package version and checksums.
- Input and output checksums.
- Complete recipe parameters and pass order.
- MAE, RMSE, absolute-error percentiles, maximum error, per-channel statistics, and luminance SSIM.
- Boundary or kernel exceptions with evidence.
- Visual crops around stars, bright structures, dark lanes, and image edges.
