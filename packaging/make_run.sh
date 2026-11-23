#!/bin/sh
# Usage: packaging/make_run.sh <version> <dist-dir-with-Tessera> <out-dir>
set -e
VERSION="$1"; DIST="$2"; OUT="$3"
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(dirname "$HERE")
STAGE=$(mktemp -d); mkdir -p "$OUT"
cp -r "$DIST/Tessera" "$STAGE/Tessera"
cp "$ROOT/assets/icon.png" "$STAGE/Tessera/icon.png"
cp "$HERE/tessera.desktop" "$STAGE/Tessera/tessera.desktop"
BASE="Tessera-$VERSION-Linux-x86_64"
# portable archive
tar -C "$STAGE" -czf "$OUT/$BASE.tar.gz" Tessera
# self-extracting installer = header script + the same archive
sed "s/@VERSION@/$VERSION/g" "$HERE/run-header.sh" > "$OUT/$BASE.run"
cat "$OUT/$BASE.tar.gz" >> "$OUT/$BASE.run"
chmod +x "$OUT/$BASE.run"
rm -rf "$STAGE"
ls -lh "$OUT"
