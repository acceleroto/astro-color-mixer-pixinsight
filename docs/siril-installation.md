# Siril installation and compatibility

ACE for Siril is an independent multi-file Python package. It is not an
official Siril script and must not be copied into Siril's managed script
repository. The package is licensed for non-commercial use under
`LICENSE.md`.

## Install the alpha release

1. Download `ACE-for-Siril-0.1.0-alpha.1.zip` and its `.sha256` file from the
   GitHub Release.
2. Verify the checksum with the operating system's SHA-256 tool.
3. Extract the archive into a user-owned Siril script directory. The extracted
   path should be:

   `Acceleroto/ACE for Siril.py`

   Keep the launcher beside the `Acceleroto/ace_siril/` package directory.
4. In Siril, open Preferences and add the directory containing `Acceleroto`
   under Script Storage Directories. Do not put it in Siril's managed
   downloaded-script repository.
5. Refresh the script list from Preferences, or run `reloadscripts`, and
   restart Siril if the menu does not update.
6. Launch it from `Python Scripts` → `Acceleroto` → `ACE for Siril`.

Selecting the menu item is all that is required to run the program. Siril
invokes the Python script runner internally; users do not compile the files or
manually type a `pyscript` command.

## Updating or rolling back

Quit ACE for Siril and replace the existing `Acceleroto` folder with the one
from the newer release. Keep any saved recipe JSON files outside that folder.
Refresh or restart Siril after updating. To roll back, restore the previous
folder from a backup or extract its earlier release ZIP.

## Supported contract

- ACE for Siril `0.1.0-alpha.1`.
- ACE algorithm reference `0.9.600`.
- Python 3.9 or newer.
- Siril 1.4.4 on macOS, the manually tested alpha host.
- `sirilpy` supplied by the tested Siril build, version `1.0.25` or newer.
- NumPy supplied by the Siril environment.
- SciPy, PyQt6, and Pillow available in that same environment.

Siril 1.5.x, Linux, and Windows are not compatibility claims for this alpha.
The package is not quantitatively parity-validated against PixInsight.

The package imports without `sirilpy`; host access is lazy and occurs only
through `SirilAdapter.connect()` inside Siril. This keeps numerical tests
usable outside Siril and produces a focused error when the host module is
missing.

## Dependencies

The launcher calls Siril's `sirilpy.ensure_installed()` for SciPy, PyQt6, and
Pillow before importing the ACE application. NumPy and `sirilpy` must already
come from the Siril environment. The first launch may require an Internet
connection while Siril installs a missing dependency.

Do not install a second unrelated Python environment for the Siril launcher.

## Development installation

From a checkout:

```text
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python tools/verify_reference_package.py
.venv/bin/python -m pytest -q
```

On Windows, use `.venv\Scripts\python.exe` for the equivalent commands.

## Alpha host smoke evidence

The first alpha was manually exercised in Siril 1.4.4 on macOS with a small
RGB FITS workflow. The smoke test covered launcher startup, the main preview
and controls, global and local adjustments, stars/starless behavior, recipe
round-tripping, output creation, cancellation, and source-change safety.
Automated adapter tests use `FakeSirilHost` for deterministic host contracts;
they are not a substitute for the recorded manual host test.
