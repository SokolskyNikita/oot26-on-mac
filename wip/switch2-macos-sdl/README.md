# The Switch 2 Pro Controller under SDL3 on macOS

Small probes of how SDL3 sees a Switch 2 Pro Controller (USB `057e:2069`) on this Mac, as Lichii's SDL input
driver would. Run on 2026-11-26 over USB-C; no emulator is started.

## What the outputs show

- **Homebrew SDL 3.4.20, which the pinned app links** (`/opt/homebrew/opt/sdl3/lib/libSDL3.0.dylib`, revision
  `SDL-release-3.4.20-0-gf00dc919c`): with `SDL_JOYSTICK_MFI=0` the pad is a plain joystick named "Nintendo
  Switch 2 Pro Controller", not a gamepad: 21 buttons, 4 axes, no hat, and no gyro or accelerometer (SDL offers
  sensors only for gamepads). Battery state unknown. This is why `tools/harness/pads/pro2.json` binds by SDL joystick numbers.
- **A later SDL revision built in a Lichii tree** (its own static SDL with libusb; it also reports 3.4.20, revisions
  `SDL-3.4.20-build-386-80` to `-85`, as `local/*.txt` show): SDL's HIDAPI Switch 2 driver takes the pad and it
  is a gamepad, "Nintendo Switch Pro Controller" of type Switch Pro: 15 buttons, 6 axes, gyro and accelerometer at
  250 Hz, rumble. Every button arrived under its expected name, Plus as `start` and Minus
  as `back`, plus `guide`, `misc1`, `misc2` and the two back paddles. Battery state still unknown.
- **Plugged in before start (cold plug), on that later revision:** some runs opened the pad with every input reading as
  held (all buttons down, sticks at full) and `start`/`back` repeating thousands of times. In the one such run
  with the driver's init logged, its last init command (`03 0a`, sent a second time) got no answer after 105 ms.
  Other cold-plug runs were normal. What decides between the two was not settled.

## Files

| File | What |
| --- | --- |
| `probe.c` | Lists gamepads as Lichii's SDL driver sees them (the same hints as `src/input_common/drivers/sdl_driver.cpp` on macOS) and prints presses by name: `local/probe [SECONDS]` |
| `sensors.c` | Per joystick: driver route, sensors and their rate and values, battery |
| `rawdump.c` | Opens the pad as a gamepad, then prints the first bytes of its raw HID reports |
| `usbreset.c` | libusb: reset the pad on the bus, so it comes back uninitialized as after a replug: `SRC=usbreset.c OUT=usbreset ./build-probe.sh LICHII_TREE` |
| `build-probe.sh LICHII_TREE` | Builds a probe against a configured Lichii tree's static SDL3 (`cmake --build … --target SDL3-static`): `SRC=` another file, `OUT=` its name, `BUILD=`/`LIBUSB=` another build folder or libusb |

`sensors.c` builds against Homebrew SDL directly (the command is in its header). `local/` (not tracked) holds the
built probes and their outputs.
