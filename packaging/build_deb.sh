#!/usr/bin/env bash
# Build the Groceryslim .deb package (architecture: all).
#
# Usage:
#   packaging/build_deb.sh            # build dist/groceryslim_<version>_all.deb
#   packaging/build_deb.sh --install  # build, then install with apt (asks for sudo)
#   VERSION=0.2.0 packaging/build_deb.sh
#
# Requirements: dpkg-deb, coreutils, gzip; optional desktop-file-validate.
set -euo pipefail

umask 022
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
PKG="groceryslim"
VERSION="${VERSION:-$(tr -d ' \n' < "$HERE/VERSION")}"
ARCH="all"
BUILD="$HERE/.build/${PKG}_${VERSION}_${ARCH}"
DIST="$ROOT/dist"
OUT="$DIST/${PKG}_${VERSION}_${ARCH}.deb"
if [ -z "$VERSION" ]; then
  echo "ERROR: version is empty (check packaging/VERSION)" >&2
  exit 1
fi
if ! command -v dpkg-deb >/dev/null 2>&1; then
  echo "ERROR: dpkg-deb not found. Run this on Debian/Ubuntu (or install dpkg-dev)." >&2
  exit 1
fi

echo "==> Building $PKG $VERSION ($ARCH)"
rm -rf "$BUILD"
mkdir -p "$BUILD/DEBIAN" "$BUILD/opt/$PKG/apps" "$DIST"

# --- /opt/groceryslim (read-only app sources) ------------------------------
cp -a "$ROOT/apps/barcode-inventory" "$BUILD/opt/$PKG/apps/"
cp -a "$ROOT/apps/spoilage-tracker"  "$BUILD/opt/$PKG/apps/"
find "$BUILD/opt" -type d \( -name '__pycache__' -o -name 'node_modules' \
  -o -name '.wrangler' -o -name '.pytest_cache' -o -name '.venv' \) \
  -prune -exec rm -rf {} +
find "$BUILD/opt" -type f -name '*.pyc' -delete
install -m644 "$ROOT/LICENSE" "$BUILD/opt/$PKG/LICENSE"
install -m644 "$HERE/README.md" "$BUILD/opt/$PKG/README.md"
install -m644 "$HERE/VERSION" "$BUILD/opt/$PKG/VERSION"
install -m644 "$HERE/setup-answers.example.json" \
  "$BUILD/opt/$PKG/setup-answers.example.json"

# --- launcher, setup model + wizard + commands ------------------------------
for mod in launcher.py setup_model.py wizard.py; do
  install -Dm644 "$HERE/$mod" "$BUILD/usr/lib/$PKG/$mod"
done
for cmd in "$HERE"/bin/*; do
  install -Dm755 "$cmd" "$BUILD/usr/bin/$(basename "$cmd")"
done

# --- desktop entries + validation ------------------------------------------
mkdir -p "$BUILD/usr/share/applications"
install -m644 "$HERE/desktop/"*.desktop "$BUILD/usr/share/applications/"
if command -v desktop-file-validate >/dev/null 2>&1; then
  desktop-file-validate "$HERE/desktop/"*.desktop
  echo "==> desktop files valid"
fi

# --- icons ------------------------------------------------------------------
for size_dir in "$HERE"/icons/png/*; do
  size="$(basename "$size_dir")"
  mkdir -p "$BUILD/usr/share/icons/hicolor/$size/apps"
  install -m644 "$size_dir"/*.png "$BUILD/usr/share/icons/hicolor/$size/apps/"
done
mkdir -p "$BUILD/usr/share/icons/hicolor/scalable/apps"
install -m644 "$HERE"/icons/svg/*.svg "$BUILD/usr/share/icons/hicolor/scalable/apps/"

# --- AppStream metadata (app store / App Center listing) --------------------
METAINFO="io.github.punkmaxxx.groceryslim.metainfo.xml"
install -Dm644 "$HERE/metainfo/$METAINFO" "$BUILD/usr/share/metainfo/$METAINFO"
if command -v appstreamcli >/dev/null 2>&1; then
  appstreamcli validate --no-net "$HERE/metainfo/$METAINFO"
  echo "==> AppStream metadata valid"
fi

# --- docs -------------------------------------------------------------------
DOCDIR="$BUILD/usr/share/doc/$PKG"
mkdir -p "$DOCDIR/screenshots"
install -m644 "$ROOT/LICENSE" "$DOCDIR/LICENSE"
install -m644 "$HERE/README.md" "$DOCDIR/README.md"
install -m644 "$HERE/setup-answers.example.json" "$DOCDIR/setup-answers.example.json"
install -m644 "$HERE/deb/copyright" "$DOCDIR/copyright"
install -m644 "$HERE/screenshots/"*.png "$DOCDIR/screenshots/"
gzip -9nc "$HERE/deb/changelog" > "$DOCDIR/changelog.gz"
chmod 644 "$DOCDIR/changelog.gz"

# --- DEBIAN metadata --------------------------------------------------------
INSTALLED_SIZE="$(du -sk "$BUILD" | cut -f1)"
sed -e "s/__VERSION__/$VERSION/" -e "s/__INSTALLED_SIZE__/$INSTALLED_SIZE/" \
  "$HERE/deb/control.template" > "$BUILD/DEBIAN/control"
chmod 644 "$BUILD/DEBIAN/control"
install -m755 "$HERE/deb/postinst" "$BUILD/DEBIAN/postinst"
install -m755 "$HERE/deb/postrm" "$BUILD/DEBIAN/postrm"
# md5sums of every packaged file (path relative to /)
(
  cd "$BUILD"
  find . -path ./DEBIAN -prune -o -type f -print0 \
    | xargs -0 md5sum \
    | sed 's/^\([0-9a-f]*\)  \.\//\1  /' \
    | sort -k2 \
    > DEBIAN/md5sums
)
chmod 644 "$BUILD/DEBIAN/md5sums"

# --- build ------------------------------------------------------------------
dpkg-deb --root-owner-group --build "$BUILD" "$OUT" >/dev/null
echo "==> Built: $OUT"
echo "    size:    $(du -h "$OUT" | cut -f1)"
echo "    sha256:  $(sha256sum "$OUT" | cut -d' ' -f1)"
echo
dpkg-deb --info "$OUT" | sed -n '1,14p'

if [ "${1:-}" = "--install" ]; then
  echo "==> Installing with apt (sudo required) ..."
  if command -v sudo >/dev/null 2>&1 && [ "$(id -u)" != "0" ]; then
    sudo apt-get install -y "$OUT"
  else
    apt-get install -y "$OUT"
  fi
fi
