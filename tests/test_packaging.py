"""The version, source file and checksum that a release writes in several places."""

import os
import re
import subprocess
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


def test_every_way_to_install_brings_the_icon_the_menus_ask_for():
    logo = ROOT / "g502hub" / "gui" / "assets" / "logo.svg"
    assert logo.read_bytes() == (ROOT / "website" / "logo.svg").read_bytes()
    place = "icons/hicolor/scalable/apps"
    for path in ("packaging/aur/PKGBUILD", "packaging/local/PKGBUILD", "packaging/deb/build.sh", "packaging/deb/test.sh",
                 "tools/install-desktop.sh", "install.sh"):
        assert f"{place}/g502-hub.svg" in (ROOT / path).read_text(), path
    for path in ("packaging/g502-hub.desktop", "tools/install-desktop.sh", "g502hub/gui/system.py"):
        assert "\nIcon=g502-hub\n" in (ROOT / path).read_text(), path


def test_a_checkout_adds_the_menu_entry_and_its_icon(tmp_path):
    subprocess.run(["sh", ROOT / "tools" / "install-desktop.sh"], check=True, capture_output=True,
                   env={**os.environ, "XDG_DATA_HOME": str(tmp_path)})
    assert "Icon=g502-hub" in (tmp_path / "applications" / "g502-hub.desktop").read_text()
    icon = tmp_path / "icons" / "hicolor" / "scalable" / "apps" / "g502-hub.svg"
    assert icon.read_bytes() == (ROOT / "website" / "logo.svg").read_bytes()
