#!/usr/bin/env bash
# Install (or refresh) the "PDF Flattener" entry in the GNOME app launcher.
set -euo pipefail

APP_ID="com.mahakan.PdfFlattener"
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="$APP_DIR/.venv/bin/python"
ICON_ROOT="$HOME/.local/share/icons/hicolor"
APPS_DIR="$HOME/.local/share/applications"

if [[ ! -x "$PYTHON" ]]; then
    echo "error: $PYTHON not found. Create the venv first: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
    exit 1
fi

# Make sure the icons exist (and are up to date)
"$PYTHON" "$APP_DIR/make_icon.py"

# Install icons in all hicolor sizes + scalable SVG
for size in 16 24 32 48 64 128 256 512; do
    install -Dm644 "$APP_DIR/assets/icon-$size.png" \
        "$ICON_ROOT/${size}x${size}/apps/$APP_ID.png"
done
install -Dm644 "$APP_DIR/assets/icon.svg" \
    "$ICON_ROOT/scalable/apps/$APP_ID.svg"

# Desktop entry
mkdir -p "$APPS_DIR"
cat > "$APPS_DIR/$APP_ID.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=PDF Flattener
Comment=Turn PDF pages into images so the text can't be selected
Exec="$PYTHON" "$APP_DIR/app.py" %F
Path=$APP_DIR
Icon=$APP_ID
Terminal=false
Categories=Office;
Keywords=PDF;flatten;rasterize;image;screenshot;
StartupNotify=true
StartupWMClass=$APP_ID
MimeType=application/pdf;
EOF

desktop-file-validate "$APPS_DIR/$APP_ID.desktop"
update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t "$ICON_ROOT" >/dev/null 2>&1 || true

echo "Installed launcher entry: $APPS_DIR/$APP_ID.desktop"
echo "Installed icons:          $ICON_ROOT/<size>/apps/$APP_ID.png"
