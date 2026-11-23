#!/bin/sh
# Tessera @VERSION@ self-extracting installer (.run). No root needed.
#   ./Tessera-@VERSION@-Linux-x86_64.run                 install to ~/.local/opt/Tessera
#   sudo ./Tessera-@VERSION@-Linux-x86_64.run            install to /opt/Tessera (system-wide)
#   ./Tessera-@VERSION@-Linux-x86_64.run --prefix DIR    custom location
#   ./Tessera-@VERSION@-Linux-x86_64.run --uninstall     remove an installation
#   ./Tessera-@VERSION@-Linux-x86_64.run --extract DIR   only unpack the files
set -e
NAME=Tessera
PREFIX=""
ACTION=install
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix)    PREFIX="$2"; shift 2 ;;
    --uninstall) ACTION=uninstall; shift ;;
    --extract)   ACTION=extract; PREFIX="$2"; shift 2 ;;
    -h|--help)   sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

if [ "$(id -u)" -eq 0 ]; then
  [ -n "$PREFIX" ] || PREFIX="/opt/$NAME"
  BIN_DIR="/usr/local/bin"; APP_DIR="/usr/local/share/applications"; ICON_DIR="/usr/local/share/icons/hicolor/512x512/apps"
else
  [ -n "$PREFIX" ] || PREFIX="$HOME/.local/opt/$NAME"
  BIN_DIR="$HOME/.local/bin"; APP_DIR="$HOME/.local/share/applications"; ICON_DIR="$HOME/.local/share/icons/hicolor/512x512/apps"
fi

if [ "$ACTION" = uninstall ]; then
  rm -f "$BIN_DIR/tessera" "$APP_DIR/tessera.desktop" "$ICON_DIR/tessera.png"
  rm -rf "$PREFIX"
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true
  echo "$NAME removed from $PREFIX"; exit 0
fi

SKIP=$(awk '/^__ARCHIVE_BELOW__$/ { print NR + 1; exit 0 }' "$0")
if [ "$ACTION" = extract ]; then
  [ -n "$PREFIX" ] || { echo "--extract needs a directory" >&2; exit 1; }
  mkdir -p "$PREFIX"; tail -n +"$SKIP" "$0" | tar xz -C "$PREFIX"; echo "Extracted to $PREFIX"; exit 0
fi

echo "Installing $NAME @VERSION@ to $PREFIX ..."
rm -rf "$PREFIX"; mkdir -p "$PREFIX" "$BIN_DIR" "$APP_DIR" "$ICON_DIR"
tail -n +"$SKIP" "$0" | tar xz -C "$PREFIX" --strip-components=1
ln -sf "$PREFIX/$NAME" "$BIN_DIR/tessera"
cp "$PREFIX/icon.png" "$ICON_DIR/tessera.png"
sed -e "s|@EXEC@|$PREFIX/$NAME|" -e "s|@ICON@|$ICON_DIR/tessera.png|" "$PREFIX/tessera.desktop" > "$APP_DIR/tessera.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true
if command -v ldconfig >/dev/null 2>&1 && ! ldconfig -p 2>/dev/null | grep -q libxcb-cursor; then
  echo "Note: libxcb-cursor0 is missing; Qt needs it on X11. Debian/Ubuntu: sudo apt install libxcb-cursor0"
fi
echo "Done. Start it from the application menu or run: tessera"
case ":$PATH:" in *":$BIN_DIR:"*) ;; *) echo "(add $BIN_DIR to PATH to use the 'tessera' command)";; esac
exit 0
__ARCHIVE_BELOW__
