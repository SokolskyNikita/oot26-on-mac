#!/bin/bash
# replay.sh LABEL [ENV=VALUE ...]: replay a recorded GPU trace offline (no game, no emulator lock) and count the
# speckled frames. TRACE=path is the .lxtrace to replay (required; README.md says how to record one). Uses the
# eden-cli that `build.sh cli` makes (override with CLI=path), a private data folder (build/keep/speck/replay/user,
# found because the replay runs from there), and the pinned build's MoltenVK (MVK=path). FRAMES=n is the number of
# presents (default 20).
set -u
REPO=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
HERE=$(cd "$(dirname "$0")" && pwd); S=${SPECKS_LOCAL:-$REPO/build/keep/speck}; W=$S/replay
[ $# -ge 1 ] || { sed -n '2,6p' "$0"; exit 2; }
LABEL=$1; shift
case "$LABEL" in ""|*/*|.*) echo "bad label: $LABEL" >&2; exit 2;; esac
[ -n "${TRACE:-}" ] || { echo "TRACE=path to a .lxtrace is required" >&2; exit 2; }
CLI=${CLI:-$REPO/build/src/lichii/build/release/bin/eden-cli}
MVK=${MVK:-$REPO/build/app/lichii.app/Contents/Frameworks/libMoltenVK.dylib}
for f in "$TRACE" "$CLI" "$MVK"; do
    [ -e "$f" ] || { echo "missing: $f" >&2; exit 1; }
done
OUT=$W/out-$LABEL; rm -rf "$OUT"; mkdir -p "$W/user" "$OUT"
cd "$W" || exit 1
env LIBVULKAN_PATH="$MVK" MVK_P60_NO_APPNAP=1 "$@" "$CLI" --replay "$TRACE" --out "$OUT" --frames "${FRAMES:-20}" > "$OUT/replay.log" 2>&1
echo "$LABEL: replay exit $? ($*)"
cp "$W/user/log/eden_log.txt" "$OUT/eden_log.txt" 2>/dev/null
uv run -q --with pillow --with numpy python "$HERE/whitecount.py" "$OUT" | tail -1 | sed "s|$W/||"
