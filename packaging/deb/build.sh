#!/bin/sh
# Build dist/g502-hub_<version>-1_all.deb for Debian and Ubuntu, from this checkout.
# Runs on Ubuntu 26.04 or later (the first with PySide6 packages). Needs:
#   sudo apt install git python3 python3-build python3-setuptools clang llvm lld dpkg-dev
# The release workflow (.github/workflows/deb.yml) runs it, then installs and tests the package.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
cd "$root"
version=$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
deb_version="$version-1"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
pkg="$work/g502-hub"

# The app, as the wheel lays it out (code, translations, pictures, the bridge DLLs)
sh bridge/logitechled/build.sh
rm -rf build
python3 -m build --wheel --no-isolation --outdir "$work/wheel" >/dev/null
site="$pkg/usr/lib/python3/dist-packages"
mkdir -p "$site"
python3 -m zipfile -e "$work"/wheel/*.whl "$site"
[ -f "$site/g502hub/bridge_bin/x64/LogitechLed.dll" ] || { echo "the bridge DLLs are missing" >&2; exit 1; }

# The two commands the wheel's entry points would make
mkdir -p "$pkg/usr/bin"
for cmd in "g502hub g502hub.cli" "g502hub-gui g502hub.gui.app"; do
    set -- $cmd
    printf '#!/usr/bin/python3\nimport sys\nfrom %s import main\nsys.exit(main())\n' "$2" > "$pkg/usr/bin/$1"
    chmod 755 "$pkg/usr/bin/$1"
done

install -Dm644 udev/70-g502-hub.rules "$pkg/usr/lib/udev/rules.d/70-g502-hub.rules"
install -Dm644 packaging/g502-hub.desktop "$pkg/usr/share/applications/g502-hub.desktop"
install -Dm644 g502hub/gui/assets/logo.svg "$pkg/usr/share/icons/hicolor/scalable/apps/g502-hub.svg"
install -Dm644 LICENSE "$pkg/usr/share/doc/g502-hub/copyright"

mkdir -p "$pkg/DEBIAN"
sed -e "s/@VERSION@/$deb_version/" -e "s/@SIZE@/$(du -sk --exclude=DEBIAN "$pkg" | cut -f1)/" \
    packaging/deb/control > "$pkg/DEBIAN/control"
install -m755 packaging/deb/postinst "$pkg/DEBIAN/postinst"
find "$pkg" -type d -exec chmod 755 {} +
find "$pkg/usr" -type f ! -path "$pkg/usr/bin/*" -exec chmod 644 {} +

mkdir -p dist
dpkg-deb --build --root-owner-group -Zxz "$pkg" "dist/g502-hub_${deb_version}_all.deb" >/dev/null
echo "dist/g502-hub_${deb_version}_all.deb"
