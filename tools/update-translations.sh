#!/usr/bin/env bash
# Update and compile Qt translations for G502 Hub
set -euo pipefail

cd "$(dirname "$0")/.."

LUPDATE=$(which pyside6-lupdate || which lupdate-qt6 || which /usr/lib/qt6/bin/lupdate || which lupdate)
LRELEASE=$(which pyside6-lrelease || which lrelease-qt6 || which /usr/lib/qt6/bin/lrelease || which lrelease)

echo "Using lupdate: $LUPDATE"
echo "Using lrelease: $LRELEASE"

mkdir -p g502hub/gui/translations

# Every language in g502hub/gui/i18n.py AVAILABLE_LANGUAGES gets a .ts (created if it's new)
langs=$(python3 -c 'import ast,re,sys; src=open("g502hub/gui/i18n.py").read(); d=ast.literal_eval(re.search(r"AVAILABLE_LANGUAGES = (\{.*?\})", src, re.S).group(1)); print(" ".join(c for c in d if c not in ("auto", "en_US")))')
echo "Updating translation source files (.ts): $langs"
for lang in $langs; do
    "$LUPDATE" -no-obsolete -extensions py g502hub/ -ts "g502hub/gui/translations/$lang.ts" -target-language "$lang"
done

echo "Compiling binary translation files (.qm)..."
for ts in g502hub/gui/translations/*.ts; do
    qm="${ts%.ts}.qm"
    echo "  $ts -> $qm"
    "$LRELEASE" "$ts" -qm "$qm"
done

echo "Translations successfully updated!"
