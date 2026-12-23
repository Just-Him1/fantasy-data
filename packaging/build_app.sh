#!/bin/bash
# Builds "Fantasy Data.app" from this repo. No Xcode needed.
#   ./packaging/build_app.sh           builds dist/Fantasy Data.app
#   ./packaging/build_app.sh --zip     also writes dist/FantasyData-<version>.zip
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' engine/server.py)"
LAUNCHER_VERSION="$(sed -n 's/^WANT="\(.*\)"/\1/p' packaging/FantasyData)"
if [ -z "$VERSION" ] || [ "$VERSION" != "$LAUNCHER_VERSION" ]; then
  echo "Version mismatch: engine/server.py says '$VERSION', packaging/FantasyData says '$LAUNCHER_VERSION'." >&2
  exit 1
fi

APP="dist/Fantasy Data.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/engine" "$APP/Contents/Resources/web"
cp packaging/Info.plist "$APP/Contents/Info.plist"
cp packaging/FantasyData "$APP/Contents/MacOS/FantasyData"
chmod +x "$APP/Contents/MacOS/FantasyData"
cp packaging/AppIcon.icns "$APP/Contents/Resources/AppIcon.icns"
cp engine/*.py "$APP/Contents/Resources/engine/"
cp web/index.html "$APP/Contents/Resources/web/index.html"
echo "Built $APP (version $VERSION)"

if [ "${1:-}" = "--zip" ]; then
  ZIP="dist/FantasyData-$VERSION.zip"
  rm -f "$ZIP"
  if command -v ditto >/dev/null 2>&1; then
    ditto -c -k --keepParent "$APP" "$ZIP"
  else
    (cd dist && zip -qry "FantasyData-$VERSION.zip" "Fantasy Data.app")
  fi
  echo "Wrote $ZIP"
fi
