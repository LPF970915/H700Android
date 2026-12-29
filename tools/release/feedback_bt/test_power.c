/* Exercise the staged C fragments against fake sysfs under the build dir. */
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>

#define ALOGE(...) ((void)0)
#define UPIO_BT_POWER_ON 1
#define UPIO_BT_POWER_OFF 0
#include "h700_rfkill.inc"

static void put(const char *path, const char *value) {
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    assert(fd >= 0 && write(fd, value, strlen(value)) == (ssize_t)strlen(value));
    close(fd);
}

static int fail_state, tty, uart_opens, socket_fd, aborts, closes, delays;
static int mock_power(int on) {
    return on == fail_state ? -1 : roc_set_radio(".", on);
}
static void delay(int us) { assert(us == 200000 || us == 100000); delays++; }
static int userial_socket_open(void) { return socket_fd; }
typedef int tUSERIAL_CFG;
static tUSERIAL_CFG userial_H5_cfg;
static int userial_vendor_open(tUSERIAL_CFG *p) {
    assert(p == &userial_H5_cfg);
    uart_opens++;
    return tty;
}
static void userial_vendor_close(void) { closes++; }
static void roc_abort_open(void) { aborts++; }
#define CH_MAX 4
#define BT_VND_PWR_ON 1
#define BT_VND_PWR_OFF 0
#define upio_set_bluetooth_power mock_power
#define usleep delay
#include "h700_power.inc"

int main(int argc, char **argv) {
    int fds[CH_MAX] = {-1, -1, -1, -1};
    assert(argc == 2 && !chdir(argv[1]) && !mkdir("mock", 0700) && !chdir("mock"));
    assert(roc_set_radio(".", 1) < 0 && roc_set_radio(".", -1) < 0);
    assert(!mkdir("rfkill0", 0700) && !mkdir("ctrl", 0700));
    put("rfkill0/type", "wlan\n");
    put("rfkill0/name", "sunxi-bt\n");
    put("rfkill0/state", "0\n");
    put("ctrl/type", "bluetooth-x\n");
    put("ctrl/name", "sunxi-bt\n");
    put("ctrl/state", "0\n");
    assert(!symlink("ctrl", "rfkill17") && !symlink("ctrl", "rfkill1-misleading"));
    assert(roc_set_radio(".", 1) < 0);
    put("ctrl/type", "bluetooth\n");
    put("ctrl/name", "other-radio\n");
    assert(roc_set_radio(".", 1) < 0);
    put("ctrl/name", "sunxi-bt\n");
    assert(!roc_set_radio(".", 1) && roc_attr_matches(AT_FDCWD, "ctrl/state", "1"));
    assert(!rename("rfkill17", "rfkill8") && !roc_set_radio(".", 0));
    assert(!symlink("ctrl", "rfkill3") && roc_set_radio(".", 1) < 0 && !unlink("rfkill3"));
    assert(!unlink("ctrl/state") && roc_set_radio(".", 1) < 0);
    assert(!symlink("../rfkill0/state", "ctrl/state") && roc_set_radio(".", 1) < 0);
    assert(!unlink("ctrl/state"));
    put("ctrl/state", "2X\n");
    assert(roc_set_radio(".", 1) < 0);
    put("ctrl/state", "0\n");
    assert(!roc_open_h5(fds) && !uart_opens);
    for (fail_state = 0; fail_state < 2; ++fail_state)
        assert(roc_power(1) < 0 && !roc_open_h5(fds) && !uart_opens);
    tty = -1;
    assert(!roc_power(1) && !roc_open_h5(fds) && uart_opens == 1 && !aborts);
    assert(roc_attr_matches(AT_FDCWD, "ctrl/state", "0") && !roc_power_ready);
    tty = 6;
    socket_fd = -1;
    assert(!roc_power(1) && !roc_open_h5(fds) && aborts == 1 && !roc_power_ready);
    socket_fd = 9;
    for (int cycle = 1; cycle <= 10; cycle++) {
        assert(!roc_power(1) && roc_open_h5(fds) == 1 && !roc_open_h5(fds));
        for (int i = 0; i < CH_MAX; ++i) assert(fds[i] == socket_fd);
        roc_close_h5();
        roc_close_h5();
        assert(!roc_power(0) && !roc_open_h5(fds) && closes == cycle);
    }
    assert(delays > 30 && roc_attr_matches(AT_FDCWD, "rfkill0/state", "0"));
    assert(roc_attr_matches(AT_FDCWD, "ctrl/state", "0"));
    return 0;
}
