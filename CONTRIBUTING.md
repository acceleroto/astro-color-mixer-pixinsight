# Contributing

Development occurs on the `siril-port` branch. The `main` branch mirrors the upstream PixInsight project and must not receive Siril-port commits.

## Requirements

- Python 3.9+
- A virtual environment for local development
- The development dependencies from `requirements-dev.txt`

## Local checks

```bash
python -m pytest
ruff check .
ruff format --check .
mypy src
python tools/verify_reference_package.py
```

Use test-driven development for numerical and behavioral changes. Optimized paths require a clear CPU reference path and focused numerical-equivalence tests.

## License and attribution

Contributions are accepted only for non-commercial distribution under [LICENSE.md](LICENSE.md). Preserve [ATTRIBUTION.md](ATTRIBUTION.md), identify the project as an unofficial ACE port, and do not imply endorsement by Patrick A. Cosgrove or the Siril project.

Do not commit private correspondence, unlicensed images, local FITS data, externally generated PixInsight outputs, or extracted working copies from `reference-private/`.

## Validation claims

The alpha release may be described as manually tested with Siril 1.4.4 on
macOS after the host smoke gate is recorded. Do not claim Siril 1.5.x, Linux,
or Windows compatibility, and do not claim the port is
**quantitatively parity-validated** until measured PixInsight comparisons are
documented.
