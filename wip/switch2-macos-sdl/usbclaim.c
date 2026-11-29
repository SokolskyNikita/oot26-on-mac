/* Opens the Switch 2 Pro Controller (057e:2069) with libusb and tries to claim each interface. */
#include <libusb.h>
#include <stdio.h>
int main(void) {
    libusb_context *c; libusb_init(&c);
    libusb_device_handle *h = libusb_open_device_with_vid_pid(c, 0x057e, 0x2069);
    if (!h) { printf("open failed\n"); return 1; }
    struct libusb_config_descriptor *cfg; libusb_get_active_config_descriptor(libusb_get_device(h), &cfg);
    for (int i = 0; i < cfg->bNumInterfaces; i++) {
        const struct libusb_interface_descriptor *d = &cfg->interface[i].altsetting[0];
        int act = libusb_kernel_driver_active(h, i);
        int r = libusb_claim_interface(h, i);
        printf("interface %d class %d endpoints %d kernel_driver_active=%d claim=%s\n", i, d->bInterfaceClass,
               d->bNumEndpoints, act, r ? libusb_error_name(r) : "ok");
        if (!r) libusb_release_interface(h, i);
    }
    libusb_set_auto_detach_kernel_driver(h, 1);
    int r = libusb_claim_interface(h, 0);
    printf("interface 0 with auto-detach: %s\n", r ? libusb_error_name(r) : "ok");
    libusb_close(h); libusb_exit(c); return 0;
}
