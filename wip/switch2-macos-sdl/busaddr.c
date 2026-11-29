/* Prints libusb's bus number and device address for the Switch 2 Pro Controller (057e:2069). */
#include <libusb.h>
#include <stdio.h>
int main(void) {
    libusb_context *c; libusb_device **l; libusb_init(&c);
    ssize_t n = libusb_get_device_list(c, &l);
    for (ssize_t i = 0; i < n; i++) {
        struct libusb_device_descriptor d; libusb_get_device_descriptor(l[i], &d);
        if (d.idVendor == 0x057e && d.idProduct == 0x2069)
            printf("bus %d address %d\n", libusb_get_bus_number(l[i]), libusb_get_device_address(l[i]));
    }
    libusb_free_device_list(l, 1); libusb_exit(c); return 0;
}
