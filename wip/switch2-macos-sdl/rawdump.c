/* Opens the pad as a gamepad (so SDL's Switch 2 driver initializes it), then reads its HID reports
 * through SDL's hid API and prints the first bytes of a few, untouched. */
#include <SDL3/SDL.h>
#include <stdio.h>
#include <stdlib.h>
int main(void) {
    if (!getenv("NOINIT")) SDL_Init(SDL_INIT_GAMEPAD);
    SDL_Gamepad *g = NULL;
    for (int i = 0; i < 300 && !g && !getenv("NOINIT"); i++) {
        SDL_PumpEvents(); int n; SDL_JoystickID *ids = SDL_GetGamepads(&n);
        if (n > 0) g = SDL_OpenGamepad(ids[0]);
        SDL_free(ids); SDL_Delay(10);
    }
    printf("gamepad %s\n", g ? SDL_GetGamepadName(g) : "none");
    SDL_hid_device *d = SDL_hid_open(0x057e, 0x2069, NULL);
    if (!d) { printf("hid_open failed: %s\n", SDL_GetError()); return 1; }
    unsigned char buf[128];
    for (int k = 0; k < (getenv("N") ? atoi(getenv("N")) : 8);) {
        int r = SDL_hid_read_timeout(d, buf, sizeof buf, 200);
        if (r <= 0) continue;
        printf("len %2d:", r); for (int i = 0, nb = getenv("BYTES") ? atoi(getenv("BYTES")) : 20; i < nb && i < r; i++) printf(" %02x", buf[i]); printf("\n"); k++;
    }
    SDL_hid_close(d); SDL_Quit(); return 0;
}
