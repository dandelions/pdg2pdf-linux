#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
DIST=${1:-"$ROOT/dist"}
VERSION=${2:-$(sed -n '1s/^pdg2pdf-linux (\([^)]*\)).*/\1/p' "$ROOT/debian/changelog" | cut -d- -f1)}
APP_NAME=pdg2pdf
ARCH=$(uname -m)
if [[ "$ARCH" == "x86_64" ]]; then
  ARCH_LABEL=x86_64
else
  ARCH_LABEL=arm64
fi

mkdir -p "$DIST"
BUILD_ROOT=$(mktemp -d "${TMPDIR:-/tmp}/pdg2pdf-macos.XXXXXX")
ICONSET="$BUILD_ROOT/pdg2pdf.iconset"
VENV="$BUILD_ROOT/venv"
trap 'rm -rf "$BUILD_ROOT"' EXIT

python3 -m venv "$VENV"
# shellcheck disable=SC1091
source "$VENV/bin/activate"
python -m pip install --upgrade pip
python -m pip install -r "$ROOT/requirements.txt" pyinstaller PyGObject
command -v ddjvu >/dev/null || { echo "ddjvu is required; install DjVuLibre first" >&2; exit 1; }
BREW_PREFIX=$(brew --prefix)
GI_TYPELIB_PATH=${GI_TYPELIB_PATH:-}
DYLD_LIBRARY_PATH=${DYLD_LIBRARY_PATH:-}
for formula in gtk+3 glib gobject-introspection gdk-pixbuf pango cairo harfbuzz djvulibre; do
  formula_prefix=$(brew --prefix "$formula")
  GI_TYPELIB_PATH="$formula_prefix/lib/girepository-1.0:$formula_prefix/share/gir-1.0:$GI_TYPELIB_PATH"
  DYLD_LIBRARY_PATH="$formula_prefix/lib:$DYLD_LIBRARY_PATH"
done
export GI_TYPELIB_PATH="$BREW_PREFIX/lib/girepository-1.0:$BREW_PREFIX/share/gir-1.0:$GI_TYPELIB_PATH"
export DYLD_LIBRARY_PATH="$BREW_PREFIX/lib:$DYLD_LIBRARY_PATH"
export DYLD_FALLBACK_LIBRARY_PATH="$BREW_PREFIX/lib:$DYLD_LIBRARY_PATH${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"

ICON_SOURCE="$ROOT/assets/icons/pdg2pdf-linux-512.png"
mkdir -p "$ICONSET"
for size in 16 32 128 256 512; do
  sips -z "$size" "$size" "$ICON_SOURCE" --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
  retina=$((size * 2))
  sips -z "$retina" "$retina" "$ICON_SOURCE" --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$BUILD_ROOT/pdg2pdf.icns"

# Bundle a Chinese font so the GTK interface renders CJK text even on macOS
# systems that have no CJK font installed.
FONT_DIR="$BUILD_ROOT/fonts"
mkdir -p "$FONT_DIR"
curl --fail --location --retry 3 --retry-delay 2 --connect-timeout 15 --max-time 180 \
  --output "$BUILD_ROOT/noto-sans-cjk-sc.zip" \
  https://github.com/notofonts/noto-cjk/releases/download/Sans2.004/08_NotoSansCJKsc.zip
unzip -q "$BUILD_ROOT/noto-sans-cjk-sc.zip" -d "$BUILD_ROOT/noto-fonts"
find "$BUILD_ROOT/noto-fonts" -type f -name '*.otf' -exec cp {} "$FONT_DIR/" \;
test -n "$(find "$FONT_DIR" -type f -name '*.otf' -print -quit)"
find "$FONT_DIR" -type f -name '*.otf' | sort

APP_STAGE="$BUILD_ROOT/app-stage"
mkdir -p "$APP_STAGE"

# PyInstaller collects the GTK/PyGObject modules and the bundled DjVu renderer.
pyinstaller \
  --noconfirm \
  --clean \
  --windowed \
  --name "$APP_NAME" \
  --icon "$BUILD_ROOT/pdg2pdf.icns" \
  --add-data "$ROOT/assets:assets" \
  --add-data "$FONT_DIR:fonts" \
  --add-binary "$(command -v ddjvu):." \
  --collect-all gi \
  --collect-submodules gi.repository \
  --distpath "$APP_STAGE" \
  --workpath "$BUILD_ROOT/pyinstaller-work" \
  --specpath "$BUILD_ROOT" \
  "$ROOT/pdg2pdf.py"

APP_PATH="$APP_STAGE/$APP_NAME.app"
python "$ROOT/packaging/macos/verify-app.py" "$APP_PATH"
DMG="$DIST/${APP_NAME}-${VERSION}-macos-${ARCH_LABEL}.dmg"
rm -f "$DMG"
hdiutil create \
  -volname "$APP_NAME $VERSION" \
  -srcfolder "$APP_PATH" \
  -ov \
  -format UDZO \
  "$DMG" >/dev/null

printf 'Built %s\n' "$DMG"
