from ace_siril import __version__, __version_label__
from ace_siril.models import ACE_REFERENCE_VERSION


def test_version_is_alpha_release_version() -> None:
    assert __version__ == "0.1.0a1"
    assert __version_label__ == "0.1.0-alpha.1"


def test_current_ace_reference_is_migrated_version() -> None:
    assert ACE_REFERENCE_VERSION == "0.9.600"
