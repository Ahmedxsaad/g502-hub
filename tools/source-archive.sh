#!/bin/sh
# Make dist/g502-hub-<version>.tar.gz, the source file attached to each release, from the last commit.
# The AUR package builds from it, so GitHub counts its downloads (it gives no numbers for its own
# "Source code" files).
#
#   sh tools/source-archive.sh            make it, and put its checksum in packaging/aur
#   sh tools/source-archive.sh --check    make it, and fail unless packaging/aur has its checksum
#
# The same code always gives the same file: no dates or commit ids in it, and packaging/aur is left
# out, since a file can't hold its own checksum. The README's banner is left out too: nobody runs it.
set -eu
cd "$(dirname "$0")/.."
aur=packaging/aur
version=$(git show "HEAD:$aur/PKGBUILD" | sed -n 's/^pkgver=//p')
name=g502-hub-$version
mkdir -p dist
git archive --format=tar --mtime='2026-01-01 00:00:00 +0000' --prefix="$name/" 'HEAD^{tree}' -- . ":!$aur" ":!docs/images" > "dist/$name.tar"
gzip -nf "dist/$name.tar"
sum=$(sha256sum "dist/$name.tar.gz" | cut -d' ' -f1)
echo "dist/$name.tar.gz  sha256 $sum"

if [ "${1:-}" = --check ]; then
    for f in PKGBUILD .SRCINFO; do
        grep -q "$sum" "$aur/$f" || { echo "$aur/$f has another checksum: run tools/source-archive.sh" >&2; exit 1; }
    done
    exit
fi
sed -i "s/^sha256sums=.*/sha256sums=('$sum')/" "$aur/PKGBUILD"
sed -i "s/^\(.sha256sums = \).*/\1$sum/" "$aur/.SRCINFO"
[ -z "$(git status --porcelain -- . ":!$aur")" ] || echo "note: changes that aren't committed are not in it" >&2
