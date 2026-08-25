# Release checklist

This project is a non-commercial, unofficial ACE 0.9.600 port. The first
Siril port release is `0.1.0-alpha.1`. Release artifacts must preserve
`LICENSE.md` and `ATTRIBUTION.md`.

## Automated gates

- `python -m pytest -q` passes with `QT_QPA_PLATFORM=offscreen`.
- `ruff format --check .`, `ruff check .`, and `mypy src` pass.
- `tools/verify_reference_package.py` verifies the pinned ZIP hashes and
  expected members.
- `tools/validate_fixture_metrics.py` validates the executable fixture
  manifest.
- `python -m build --sdist --wheel` and
  `tools/check_package_artifact.py` pass.
- `tools/package_siril_script.py --output dist/ACE-for-Siril-0.1.0-alpha.1.zip`
  creates the user-facing ZIP and SHA-256 sidecar.
- `tools/check_siril_package.py` validates the ZIP contents and checksum.
- Two package builds from the same checkout are byte-identical.
- `tools/profile_engine.py` completes and its IMX571 projection is reviewed
  against the 2.5 GiB target.

## Manual alpha evidence

- Install the generated ZIP into a clean, user-owned Siril script directory.
- Confirm the menu entry appears under `Python Scripts` → `Acceleroto` →
  `ACE for Siril`.
- Run the smoke workflow in [siril-installation.md](siril-installation.md)
  on Siril 1.4.4 on macOS.
- Record launcher startup, host layout, dtype, orientation, output creation,
  cancellation, and source-change behavior.
- Do not describe Siril 1.5.x, Linux, or Windows as supported by this alpha.
- Add measured external outputs before making any quantitative ACE parity
  claim. Until then, use only the documented Siril 1.4.4/macOS test claim.
