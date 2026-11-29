/* Lists SDL gamepads the way Lichii's SDL driver sees them and prints button presses by name.
 *
 * Build against the SDL3 that a Lichii tree built (static, with its libusb):
 *   ./build-probe.sh LICHII_TREE
 * Run:
 *   local/probe [SECONDS]      (default 20; press buttons during it)
 *
 * The hints are the ones src/input_common/drivers/sdl_driver.cpp sets on macOS. */
#include <SDL3/SDL.h>
#include <stdio.h>
#include <stdlib.h>

static const char *type_name(SDL_GamepadType t) {
    switch (t) {
    case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_PRO: return "NINTENDO_SWITCH_PRO";
    case SDL_GAMEPAD_TYPE_STANDARD: return "STANDARD";
    case SDL_GAMEPAD_TYPE_UNKNOWN: return "UNKNOWN";
    default: return "other";
    }
}

int main(int argc, char **argv) {
    int seconds = argc > 1 ? atoi(argv[1]) : 20;
    SDL_SetHint(SDL_HINT_HIDAPI_LIBUSB_GAMECUBE, "0");
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_STEAM, "1");
    SDL_SetHint(SDL_HINT_GAMECONTROLLER_SENSOR_FUSION, "1");
    SDL_SetHint(SDL_HINT_AUTO_UPDATE_SENSORS, "1");
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_JOY_CONS, "1");
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");
    SDL_SetLogPriority(SDL_LOG_CATEGORY_INPUT, SDL_LOG_PRIORITY_DEBUG);

    int v = SDL_GetVersion();
    printf("SDL %d.%d.%d (%s)\n", SDL_VERSIONNUM_MAJOR(v), SDL_VERSIONNUM_MINOR(v), SDL_VERSIONNUM_MICRO(v),
           SDL_GetRevision());
    if (!SDL_Init(SDL_INIT_GAMEPAD | SDL_INIT_EVENTS)) {
        printf("SDL_Init failed: %s\n", SDL_GetError());
        return 1;
    }

    Uint64 end = SDL_GetTicks() + (Uint64)seconds * 1000;
    int opened = 0;
    SDL_Event e;
    while (SDL_GetTicks() < end) {
        while (SDL_PollEvent(&e)) {
            switch (e.type) {
            case SDL_EVENT_GAMEPAD_ADDED: {
                SDL_JoystickID id = e.gdevice.which;
                SDL_Gamepad *g = SDL_OpenGamepad(id);
                if (!g) { printf("open %u failed: %s\n", id, SDL_GetError()); break; }
                opened++;
                SDL_Joystick *j = SDL_GetGamepadJoystick(g);
                char guid[64];
                SDL_GUIDToString(SDL_GetJoystickGUID(j), guid, sizeof guid);
                printf("ADDED id=%u name=\"%s\" type=%s vid=%04x pid=%04x guid=%s path=%s\n", id,
                       SDL_GetGamepadName(g), type_name(SDL_GetGamepadType(g)), SDL_GetGamepadVendor(g),
                       SDL_GetGamepadProduct(g), guid, SDL_GetGamepadPath(g) ? SDL_GetGamepadPath(g) : "-");
                printf("  buttons=%d axes=%d gyro=%d accel=%d rumble=%d\n", SDL_GetNumJoystickButtons(j),
                       SDL_GetNumJoystickAxes(j), SDL_GamepadHasSensor(g, SDL_SENSOR_GYRO),
                       SDL_GamepadHasSensor(g, SDL_SENSOR_ACCEL),
                       SDL_GetBooleanProperty(SDL_GetGamepadProperties(g), SDL_PROP_GAMEPAD_CAP_RUMBLE_BOOLEAN, false));
                char *m = SDL_GetGamepadMapping(g);
                printf("  mapping=%s\n", m ? m : "-");
                SDL_free(m);
                fflush(stdout);
                break;
            }
            case SDL_EVENT_GAMEPAD_REMOVED:
                printf("REMOVED id=%u\n", e.gdevice.which);
                break;
            case SDL_EVENT_GAMEPAD_BUTTON_DOWN:
                printf("t=%5.1fs DOWN %s\n", SDL_GetTicks() / 1000.0,
                       SDL_GetGamepadStringForButton((SDL_GamepadButton)e.gbutton.button));
                fflush(stdout);
                break;
            case SDL_EVENT_GAMEPAD_AXIS_MOTION:
                if (e.gaxis.value > 24000 || e.gaxis.value < -24000) {
                    printf("t=%5.1fs AXIS %s %d\n", SDL_GetTicks() / 1000.0,
                           SDL_GetGamepadStringForAxis((SDL_GamepadAxis)e.gaxis.axis), e.gaxis.value);
                    fflush(stdout);
                }
                break;
            }
        }
        SDL_Delay(5);
    }
    printf("done: %d gamepad(s) opened\n", opened);
    SDL_Quit();
    return 0;
}
