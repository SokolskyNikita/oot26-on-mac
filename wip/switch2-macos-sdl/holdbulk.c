/* Holds the Switch 2 Pro Controller's bulk interface (1) for N seconds, as another program would. */
#include <libusb.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
int main(int argc, char **argv) {
    libusb_context *c; libusb_init(&c);
    libusb_device_handle *h = libusb_open_device_with_vid_pid(c, 0x057e, 0x2069);
    if (!h) { printf("open failed\n"); return 1; }
    int r = libusb_claim_interface(h, 1);
    printf("holding interface 1: %s\n", r ? libusb_error_name(r) : "ok"); fflush(stdout);
    sleep(argc > 1 ? atoi(argv[1]) : 8);
    libusb_release_interface(h, 1); libusb_close(h); libusb_exit(c); return 0;
}
