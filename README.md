# Astro Contrast Enhancer for Siril

![ACE for Siril alpha screenshot](docs/images/ACE_for_Siril_alpha1_screenshot01.png)

This `siril-port` branch is the development home for an unofficial, non-commercial Python port of Patrick A. Cosgrove's Astro Contrast Enhancer (ACE) for [Siril](https://siril.org/).

The current public release is `0.1.0-alpha.2`, targeting ACE 0.9.600. Alpha 2
adds the refined ACE-style Qt interface, stable sidebar sizing, local pass
scrolling, clearer protection controls, and improved preview and cancellation
controls. It has been manually exercised in Siril 1.4.4 on macOS. Siril 1.5.x,
Linux, and Windows remain unverified, and this project does not claim
quantitative PixInsight parity.

## Branches

- `main` mirrors [the upstream PixInsight repository](https://github.com/cosgrovescosmos/astro-color-mixer-pixinsight).
- `siril-port` contains the Siril port and its development records.

Upstream updates are reviewed and incorporated intentionally. The target reference version never changes silently.

## Validation status

Development uses deterministic synthetic fixtures, slow numerical references, property tests, Siril integration tests, preview/final consistency checks, visual QA, and memory/performance profiling.

The maintainer does not have PixInsight. Quantitative comparisons against ACE
will be coordinated later with an external licensed PixInsight user. The
current alpha host evidence is **Siril 1.4.4 on macOS**. Releases may be
described as tested on that host, but never as **quantitatively
parity-validated** without measured external outputs.

## Distribution

This project is distributed independently through GitHub Releases. Download
the `ACE-for-Siril-0.1.0-alpha.2.zip` artifact and its `.sha256` checksum, then
follow [the installation guide](docs/siril-installation.md). The current
non-commercial license is not an OSI-approved open-source license, so the port
does not target Siril's official open-source script repository.

## Install in Siril

1. Download the `ACE-for-Siril-0.1.0-alpha.2.zip` package and its `.sha256`
   checksum from the [GitHub Release](https://github.com/acceleroto/astro-color-mixer-pixinsight/releases/tag/v0.1.0-alpha.2).
2. Verify the checksum, then extract the package into a user-owned directory.
   Keep `Acceleroto/ACE for Siril.py` beside the
   `Acceleroto/ace_siril/` package directory.
3. In Siril, open Preferences and add the directory containing `Acceleroto`
   under **Script Storage Directories**. Refresh the script list or restart
   Siril if necessary.
4. Launch **Python Scripts → Acceleroto → ACE for Siril**.

Siril runs the launcher internally; you do not need to compile the files or
manually enter a `pyscript` command. The first launch may install SciPy,
PyQt6, and Pillow through Siril's Python environment. See the
[full installation guide](docs/siril-installation.md) for checksum, update,
rollback, and compatibility details.

See `docs/siril-installation.md`, `docs/siril-development.md`,
`docs/performance.md`, `docs/ui-parity.md`, and
`docs/validation-strategy.md` for installation, host-contract, UI scope,
memory, and validation status. The pinned ACE reference and reproducibility
checks are maintained in the development repository.

## License

This project is available for personal, educational, research, and other non-commercial use under the Cosgrove's Cosmos Non-Commercial Source License. See [LICENSE.md](LICENSE.md) and [ATTRIBUTION.md](ATTRIBUTION.md).

Copyright (c) 2026 Patrick A. Cosgrove. All rights reserved.

Commercial use, paid redistribution, or inclusion in commercial software or revenue-generating services requires prior written permission from Patrick A. Cosgrove.

If you create a fork, port, modification, or derivative work, please credit Patrick A. Cosgrove as the original author and include a visible reference and link to Cosgrove's Cosmos:

https://www.cosgrovescosmos.com

This is an unofficial derivative port. It is not endorsed or maintained by Patrick A. Cosgrove or the Siril project.
