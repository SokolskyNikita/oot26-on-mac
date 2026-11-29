/* Resets the Switch 2 Pro Controller (057e:2069) on the USB bus, so it comes back uninitialized as after a replug. */
#include <libusb.h>
#include <stdio.h>
int main(void) {
    libusb_context *c; libusb_init(&c);
    libusb_device_handle *h = libusb_open_device_with_vid_pid(c, 0x057e, 0x2069);
    if (!h) { printf("open failed\n"); return 1; }
    int r = libusb_reset_device(h);
    printf("reset: %s\n", r ? libusb_error_name(r) : "ok");
    libusb_close(h); libusb_exit(c); return r ? 1 : 0;
}
