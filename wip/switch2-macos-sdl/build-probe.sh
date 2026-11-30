#!/bin/sh
# Builds local/probe against the static SDL3 that a configured Lichii tree built (cmake --build ... --target SDL3-static).
#   ./build-probe.sh LICHII_TREE
#   SRC=rawdump.c OUT=rawdump ./build-probe.sh LICHII_TREE    (another program from this folder; usbreset.c too)
#   BUILD=build/libusb129 LIBUSB=PATH/libusb-1.0.a ./build-probe.sh LICHII_TREE    (another build folder and libusb)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
tree=${1:?usage: build-probe.sh LICHII_TREE}
b="$tree/${BUILD:-build/release}/_deps/sdl3-build"
src="$tree/.cache/cpm/sdl3/release-3.4.20"
[ -e "$b/libSDL3.a" ] || { echo "no $b/libSDL3.a" >&2; exit 1; }
mkdir -p "$here/local"
clang -O1 -o "$here/local/${OUT:-probe}" "$here/${SRC:-probe.c}" -I"$src/include" -I"$b/include" -I"$b/include-revision" \
  -I"$(brew --prefix libusb)/include/libusb-1.0" \
  "$b/libSDL3.a" "${LIBUSB:-$(brew --prefix libusb)/lib/libusb-1.0.dylib}" \
  -framework CoreFoundation -framework IOKit -framework GameController -framework CoreHaptics -framework AVFoundation \
  -framework CoreAudio -framework AudioToolbox -framework CoreVideo -framework Cocoa -framework Carbon \
  -framework ForceFeedback -framework CoreMedia -framework GameController -framework Metal -framework QuartzCore -framework UniformTypeIdentifiers -framework Security -liconv
echo "built $here/local/${OUT:-probe}"
