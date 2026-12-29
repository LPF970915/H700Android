/* H700 sunxi-bt. Included in the private staging copy of Realtek upio.c
 * and in the host fixture. Never retain a kernel-assigned rfkill index. */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <unistd.h>

static int roc_attr_matches(int dir, const char *key, const char *expected) {
    char buf[32];
    int fd = openat(dir, key, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return 0;
    ssize_t n;
    do {
        n = read(fd, buf, sizeof(buf));
    } while (n < 0 && errno == EINTR);
    close(fd);
    if (n <= 0 || n == (ssize_t)sizeof(buf)) return 0;
    if (buf[n - 1] == '\n') --n;
    return (size_t)n == strlen(expected) && !memcmp(buf, expected, n);
}

static int roc_radio_dir(const char *root) {
    DIR *list = opendir(root);
    if (list == NULL) return -1;
    int match = -1;
    for (;;) {
        errno = 0;
        struct dirent *entry = readdir(list);
        if (entry == NULL) {
            if (errno && match >= 0) {
                close(match);
                match = -1;
            }
            break;
        }
        const char *name = entry->d_name;
        if (strncmp(name, "rfkill", 6) || !name[6] ||
            name[6 + strspn(name + 6, "0123456789")]) continue;
        /* Class entries are kernel symlinks. Resolve once and keep the
         * directory fd through lookup, write and readback. */
        int dir = openat(dirfd(list), name, O_DIRECTORY | O_RDONLY | O_CLOEXEC);
        if (dir < 0) continue;
        if (!roc_attr_matches(dir, "type", "bluetooth") ||
            !roc_attr_matches(dir, "name", "sunxi-bt")) {
            close(dir);
            continue;
        }
        if (match >= 0) {
            close(match);
            close(dir);
            match = -1;
            break;
        }
        match = dir;
    }
    closedir(list);
    return match;
}

static int roc_set_radio(const char *root, int on) {
    if (on != UPIO_BT_POWER_ON && on != UPIO_BT_POWER_OFF) return -1;
    int dir = roc_radio_dir(root);
    if (dir < 0) return -1;
    const char *state = on == UPIO_BT_POWER_ON ? "1" : "0";
    int fd = openat(dir, "state", O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
    int result = -1;
    if (fd >= 0) {
        ssize_t n;
        do {
            n = write(fd, state, 1);
        } while (n < 0 && errno == EINTR);
        close(fd);
        if (n == 1 && roc_attr_matches(dir, "state", state)) result = 0;
    }
    close(dir);
    return result;
}

int upio_set_bluetooth_power(int on) {
    int status = roc_set_radio("/sys/class/rfkill", on);
    if (status) ALOGE("H700: cannot set and verify sunxi-bt power %d", on);
    return status;
}
