/* For each SDL joystick: driver route (GUID), whether SDL offers gyro/accel, the sample rate and values it
 * delivers, and the battery state SDL reports.
 *
 * Build:
 *   Homebrew SDL (what the installed Lichii links):
 *     clang -O1 -o local/sensors-brew sensors.c -I$(brew --prefix sdl3)/include -L$(brew --prefix sdl3)/lib -lSDL3
 *   A Lichii tree's static SDL:  SRC=sensors.c OUT=sensors-branch ./build-probe.sh LICHII_TREE
 * Run:
 *   SDL_JOYSTICK_MFI=0 local/sensors-brew [SECONDS]   (default 8; move the pad during it)
 *
 * The hints are the ones src/input_common/drivers/sdl_driver.cpp sets on macOS. */
#include <SDL3/SDL.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

static const char *power_name(SDL_PowerState s) {
    switch (s) {
    case SDL_POWERSTATE_ERROR: return "ERROR";
    case SDL_POWERSTATE_UNKNOWN: return "UNKNOWN";
    case SDL_POWERSTATE_ON_BATTERY: return "ON_BATTERY";
    case SDL_POWERSTATE_NO_BATTERY: return "NO_BATTERY";
    case SDL_POWERSTATE_CHARGING: return "CHARGING";
    case SDL_POWERSTATE_CHARGED: return "CHARGED";
    default: return "?";
    }
}

typedef struct { int n; float min[3], max[3], last[3]; Uint64 t0, t1; } Stat;

static void add(Stat *s, const float *d, Uint64 ts) {
    if (s->n == 0) { for (int i = 0; i < 3; i++) s->min[i] = s->max[i] = d[i]; s->t0 = ts; }
    for (int i = 0; i < 3; i++) {
        if (d[i] < s->min[i]) s->min[i] = d[i];
        if (d[i] > s->max[i]) s->max[i] = d[i];
        s->last[i] = d[i];
    }
    s->t1 = ts;
    s->n++;
}

static void report(const char *name, const Stat *s) {
    if (s->n == 0) { printf("  %s: no samples\n", name); return; }
    double secs = (s->t1 - s->t0) / 1e9;
    printf("  %s: %d samples, %.0f Hz; last (%.3f, %.3f, %.3f); range x %.3f..%.3f y %.3f..%.3f z %.3f..%.3f\n", name,
           s->n, secs > 0 ? (s->n - 1) / secs : 0.0, s->last[0], s->last[1], s->last[2], s->min[0], s->max[0],
           s->min[1], s->max[1], s->min[2], s->max[2]);
}

int main(int argc, char **argv) {
    int seconds = argc > 1 ? atoi(argv[1]) : 8;
    SDL_SetHint(SDL_HINT_HIDAPI_LIBUSB_GAMECUBE, "0");
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_STEAM, "1");
    SDL_SetHint(SDL_HINT_GAMECONTROLLER_SENSOR_FUSION, "1");
    SDL_SetHint(SDL_HINT_AUTO_UPDATE_SENSORS, "1");
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_JOY_CONS, "1");
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");

    int v = SDL_GetVersion();
    printf("SDL %d.%d.%d (%s), SDL_JOYSTICK_MFI=%s\n", SDL_VERSIONNUM_MAJOR(v), SDL_VERSIONNUM_MINOR(v),
           SDL_VERSIONNUM_MICRO(v), SDL_GetRevision(), getenv("SDL_JOYSTICK_MFI") ? getenv("SDL_JOYSTICK_MFI") : "-");
    if (!SDL_Init(SDL_INIT_GAMEPAD | SDL_INIT_JOYSTICK | SDL_INIT_EVENTS)) {
        printf("SDL_Init failed: %s\n", SDL_GetError());
        return 1;
    }
    /* Let device discovery and any driver handshake finish. */
    Uint64 settle = SDL_GetTicks() + 2000;
    while (SDL_GetTicks() < settle) { SDL_PumpEvents(); SDL_Delay(10); }

    int count = 0;
    SDL_JoystickID *ids = SDL_GetJoysticks(&count);
    printf("%d joystick(s)\n", count);
    SDL_Gamepad *g = NULL;
    SDL_Joystick *j = NULL;
    for (int k = 0; k < count; k++) {
        SDL_JoystickID id = ids[k];
        char guid[64];
        SDL_GUIDToString(SDL_GetJoystickGUIDForID(id), guid, sizeof guid);
        printf("id=%u name=\"%s\" vid=%04x pid=%04x guid=%s gamepad=%d\n", id, SDL_GetJoystickNameForID(id),
               SDL_GetJoystickVendorForID(id), SDL_GetJoystickProductForID(id), guid, SDL_IsGamepad(id));
        if (SDL_GetJoystickVendorForID(id) != 0x057e || j) continue;
        if (SDL_IsGamepad(id)) {
            g = SDL_OpenGamepad(id);
            j = g ? SDL_GetGamepadJoystick(g) : NULL;
        } else {
            j = SDL_OpenJoystick(id);
        }
        if (!j) printf("  open failed: %s\n", SDL_GetError());
    }
    SDL_free(ids);
    if (!j) { printf("no Nintendo pad opened\n"); SDL_Quit(); return 0; }

    printf("opened: buttons=%d axes=%d hats=%d connection=%d\n", SDL_GetNumJoystickButtons(j),
           SDL_GetNumJoystickAxes(j), SDL_GetNumJoystickHats(j), (int)SDL_GetJoystickConnectionState(j));
    int has_gyro = g && SDL_GamepadHasSensor(g, SDL_SENSOR_GYRO);
    int has_accel = g && SDL_GamepadHasSensor(g, SDL_SENSOR_ACCEL);
    printf("sensors: gyro=%d accel=%d%s\n", has_gyro, has_accel, g ? "" : " (not a gamepad: SDL has no sensor API for it)");
    if (has_gyro) {
        SDL_SetGamepadSensorEnabled(g, SDL_SENSOR_GYRO, true);
        printf("  gyro rate SDL states: %.0f Hz\n", SDL_GetGamepadSensorDataRate(g, SDL_SENSOR_GYRO));
    }
    if (has_accel) {
        SDL_SetGamepadSensorEnabled(g, SDL_SENSOR_ACCEL, true);
        printf("  accel rate SDL states: %.0f Hz\n", SDL_GetGamepadSensorDataRate(g, SDL_SENSOR_ACCEL));
    }

    int pct = -2;
    SDL_PowerState ps = SDL_GetJoystickPowerInfo(j, &pct);
    printf("power at open: %s, percent=%d\n", power_name(ps), pct);
    fflush(stdout);

    Stat gyro = {0}, accel = {0};
    int power_events = 0;
    Uint64 end = SDL_GetTicks() + (Uint64)seconds * 1000;
    SDL_Event e;
    while (SDL_GetTicks() < end) {
        while (SDL_PollEvent(&e)) {
            if (e.type == SDL_EVENT_GAMEPAD_SENSOR_UPDATE) {
                if (e.gsensor.sensor == SDL_SENSOR_GYRO) add(&gyro, e.gsensor.data, e.gsensor.sensor_timestamp);
                if (e.gsensor.sensor == SDL_SENSOR_ACCEL) add(&accel, e.gsensor.data, e.gsensor.sensor_timestamp);
            } else if (e.type == SDL_EVENT_JOYSTICK_BATTERY_UPDATED) {
                power_events++;
                printf("battery event: %s, percent=%d\n", power_name(e.jbattery.state), e.jbattery.percent);
            }
        }
        SDL_Delay(2);
    }
    if (has_gyro) report("gyro (rad/s)", &gyro);
    if (has_accel) report("accel (m/s^2)", &accel);
    ps = SDL_GetJoystickPowerInfo(j, &pct);
    printf("power at end: %s, percent=%d (%d battery events)\n", power_name(ps), pct, power_events);
    SDL_Quit();
    return 0;
}
