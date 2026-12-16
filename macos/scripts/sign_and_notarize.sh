#!/usr/bin/env bash
# Sign Agentline.app with a Developer ID, notarize it with Apple and staple the ticket.
#
#   AGENTLINE_SIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)" \
#   AGENTLINE_NOTARY_PROFILE=agentline-notary \
#     macos/scripts/sign_and_notarize.sh [--dry-run] [--list] [--dmg] [--app PATH]
#
#   --dry-run   print every step (with the files in signing order) and change nothing
#   --list      print only the nested code files, in the order they are signed
#   --dmg       ship a .dmg (signed, notarized, stapled) instead of a .zip
#   --app PATH  the app to sign (default macos/build/Agentline.app, from build_app.sh)
#
# Both settings come from the environment only: no identity, Apple ID or password is ever kept
# in the repository. Make the notary profile once with
#   xcrun notarytool store-credentials agentline-notary --apple-id ... --team-id ...
# which keeps the app-specific password in your login Keychain.
#
# Order: every Mach-O file inside the bundle (the bundled Python, its extension modules and
# dylibs) is signed first, deepest paths first, with the hardened runtime and a secure
# timestamp; executables get macos/Agentline.entitlements. Then the app itself (never
# `--deep`, which would sign nested code with the wrong options). Then archive, submit with
# `notarytool submit --wait`, staple, and check with codesign and spctl.
set -euo pipefail

MAC="$(cd "$(dirname "$0")/.." && pwd)"
APP="$MAC/build/Agentline.app"
ENTITLEMENTS="$MAC/Agentline.entitlements"
DRY=0
LIST=0
FORMAT=zip

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --list) LIST=1 ;;
    --dmg) FORMAT=dmg ;;
    --app)
      [[ $# -ge 2 ]] || { echo "--app needs a path" >&2; exit 2; }
      APP="$2"
      shift
      ;;
    -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

if [[ -z "${AGENTLINE_SIGN_IDENTITY:-}" || -z "${AGENTLINE_NOTARY_PROFILE:-}" ]]; then
  cat >&2 <<'MSG'
Set both before running (nothing is read from the repository):
  AGENTLINE_SIGN_IDENTITY   a "Developer ID Application: ..." identity in your keychain
                            (security find-identity -v -p codesigning lists them)
  AGENTLINE_NOTARY_PROFILE  a notarytool keychain profile
                            (xcrun notarytool store-credentials <name> --apple-id ... --team-id ...)
MSG
  exit 2
fi
IDENTITY="$AGENTLINE_SIGN_IDENTITY"
PROFILE="$AGENTLINE_NOTARY_PROFILE"

APP="${APP%/}"
if [[ ! -d "$APP/Contents" ]]; then
  echo "no app at $APP (build it with macos/scripts/build_app.sh --backend)" >&2
  exit 1
fi
if [[ ! -f "$ENTITLEMENTS" ]]; then
  echo "missing $ENTITLEMENTS" >&2
  exit 1
fi
MAIN_EXE="$APP/Contents/MacOS/$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "$APP/Contents/Info.plist" 2>/dev/null || echo Agentline)"

# Nested code in signing order: Mach-O regular files (symlinks point at files listed anyway),
# except the app's own executable, which the app signature covers. Deepest first, so a folder's
# contents are always signed before anything that could seal them.
nested_code() {
  find "$APP/Contents" -type f -print0 |
    while IFS= read -r -d '' f; do
      [[ "$f" == "$MAIN_EXE" ]] && continue
      case "$(file -b --mime-type "$f" 2>/dev/null)" in
        application/x-mach-binary*) ;;
        *) continue ;;
      esac
      rel="${f#"$APP"/}"
      slashes="${rel//[^\/]/}"
      printf '%d\t%s\n' "${#slashes}" "$f"
    done |
    LC_ALL=C sort -t $'\t' -k1,1nr -k2,2 |
    cut -f2-
}

is_executable() {
  file -b "$1" | grep -q 'executable'
}

if [[ $LIST == 1 ]]; then
  nested_code
  exit 0
fi

say() { echo "==> $*"; }
run() {
  if [[ $DRY == 1 ]]; then
    printf '+'
    printf ' %q' "$@"
    printf '\n'
  else
    "$@"
  fi
}

NAME="$(basename "$APP" .app)"
VERSION="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$APP/Contents/Info.plist" 2>/dev/null || echo dev)"
OUT_DIR="$(dirname "$APP")"
ZIP="$OUT_DIR/$NAME-$VERSION.zip"
DMG="$OUT_DIR/$NAME-$VERSION.dmg"
SIGN=(codesign --force --timestamp --options runtime --sign "$IDENTITY")

[[ $DRY == 1 ]] && echo "(dry run: nothing is signed, uploaded or changed)"

say "1. sign nested code, inside out"
count=0
while IFS= read -r f; do
  [[ -z "$f" ]] && continue
  if is_executable "$f"; then
    run "${SIGN[@]}" --entitlements "$ENTITLEMENTS" "$f"
  else
    run "${SIGN[@]}" "$f"
  fi
  count=$((count + 1))
done < <(nested_code)
say "   $count nested file(s)"

say "2. sign the app"
run "${SIGN[@]}" "$APP"
run codesign --verify --deep --strict --verbose=2 "$APP"

say "3. archive for notarization"
if [[ $FORMAT == dmg ]]; then
  ARCHIVE="$DMG"
  run rm -f "$DMG"
  run hdiutil create -volname "$NAME" -srcfolder "$APP" -ov -format UDZO "$DMG"
  run codesign --force --timestamp --sign "$IDENTITY" "$DMG"
else
  ARCHIVE="$ZIP"
  run rm -f "$ZIP"
  run ditto -c -k --sequesterRsrc --keepParent "$APP" "$ZIP"
fi

say "4. notarize (waits for Apple's answer)"
if [[ $DRY == 1 ]]; then
  run xcrun notarytool submit "$ARCHIVE" --keychain-profile "$PROFILE" --wait --output-format json
else
  result="$(xcrun notarytool submit "$ARCHIVE" --keychain-profile "$PROFILE" --wait --output-format json)"
  echo "$result"
  if ! grep -q '"status" *: *"Accepted"' <<<"$result"; then
    id="$(sed -n 's/.*"id" *: *"\([^"]*\)".*/\1/p' <<<"$result" | head -1)"
    echo "notarization was not accepted; see why with:" >&2
    echo "  xcrun notarytool log ${id:-<submission id>} --keychain-profile \"$PROFILE\"" >&2
    exit 1
  fi
fi

say "5. staple the ticket"
run xcrun stapler staple "$APP"
if [[ $FORMAT == dmg ]]; then
  run xcrun stapler staple "$DMG"
else
  # the zip sent to Apple has no ticket: make the one to ship from the stapled app
  run rm -f "$ZIP"
  run ditto -c -k --sequesterRsrc --keepParent "$APP" "$ZIP"
fi

say "6. verify"
run codesign --verify --deep --strict --verbose=2 "$APP"
run spctl -a -vv -t exec "$APP"
run xcrun stapler validate "$APP"
if [[ $FORMAT == dmg ]]; then
  run spctl -a -vv -t open --context context:primary-signature "$DMG"
fi

if [[ $DRY == 1 ]]; then
  say "dry run done"
else
  say "ready to ship: $ARCHIVE"
fi
