/* The Q HAL only checks the subsequent USERIAL_OPEN descriptor count.
 * Invalidate a previous success on every transition and on every error. */
static int roc_power_ready;
static int roc_port_ready;

static int roc_power(int state) {
    roc_power_ready = 0;
    if (state != BT_VND_PWR_OFF && state != BT_VND_PWR_ON) return -1;
    if (upio_set_bluetooth_power(UPIO_BT_POWER_OFF) != 0) return -1;
    usleep(200000);
    if (state == BT_VND_PWR_OFF) return 0;
    if (upio_set_bluetooth_power(UPIO_BT_POWER_ON) != 0) {
        upio_set_bluetooth_power(UPIO_BT_POWER_OFF);
        return -1;
    }
    usleep(100000);
    roc_power_ready = 1;
    return 0;
}

static int roc_open_h5(int *fds) {
    if (!roc_power_ready || roc_port_ready || !fds) return 0;
    if (userial_vendor_open((tUSERIAL_CFG *)&userial_H5_cfg) >= 0) {
        int fd = userial_socket_open();
        if (fd >= 0) {
            for (int i = 0; i < CH_MAX; ++i) fds[i] = fd;
            roc_port_ready = 1;
            return 1;
        }
        roc_abort_open();
    }
    roc_power(BT_VND_PWR_OFF);
    return 0;
}

static void roc_close_h5(void) {
    if (roc_port_ready) {
        userial_vendor_close();
        roc_port_ready = 0;
    }
    roc_power_ready = 0;
}
