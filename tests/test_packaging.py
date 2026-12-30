"""The version, source file and checksum that a release writes in several places."""

import re
import tomllib
from pathlib import Path

import pytest

import g502hub

ROOT = Path(__file__).resolve().parent.parent
AUR = ROOT / "packaging" / "aur"
pytestmark = pytest.mark.skipif(not (AUR / "PKGBUILD").exists(), reason="the release's source file has no packaging/aur")


def test_the_version_is_the_same_everywhere():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    pkgbuild = re.search(r"^pkgver=(.+)$", (AUR / "PKGBUILD").read_text(), re.M)[1]
    srcinfo = re.search(r"^\tpkgver = (.+)$", (AUR / ".SRCINFO").read_text(), re.M)[1]
    assert project == g502hub.__version__ == pkgbuild == srcinfo


def test_the_package_built_from_a_checkout_is_the_same_one():
    aur, local = ((ROOT / "packaging" / d / "PKGBUILD").read_text() for d in ("aur", "local"))
    for name in ("pkgname", "pkgver", "pkgrel", "pkgdesc", "arch", "url", "license", "depends", "checkdepends", "optdepends"):
        ours, theirs = (re.search(rf"^{name}=(\([^)]*\)|.*)$", text, re.M)[1] for text in (aur, local))
        assert ours == theirs, name
    ours, theirs = (re.findall(r"^    (?:install|python|sh) .*$", text, re.M) for text in (aur, local))
    assert ours == theirs and len(ours) >= 7


def test_the_aur_package_uses_the_release_file_with_a_checksum():
    pkgbuild, srcinfo = (AUR / "PKGBUILD").read_text(), (AUR / ".SRCINFO").read_text()
    url = re.search(r"^\tsource = (.+)$", srcinfo, re.M)[1]
    v = g502hub.__version__
    assert url == f"https://github.com/Ahmedxsaad/g502-hub/releases/download/v{v}/g502-hub-{v}.tar.gz"
    ours = re.search(r"^sha256sums=\('([0-9a-f]{64})'\)$", pkgbuild, re.M)
    assert ours and f"\tsha256sums = {ours[1]}\n" in srcinfo
