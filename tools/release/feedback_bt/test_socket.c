/* Host-only socket, epoll and pthread fault injection. No UART or radio. */
#include <assert.h>
#include <dirent.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdbool.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <sys/socket.h>
#include <unistd.h>

static struct {
    int uart_fd[2], signal_fd[2], epoll_fd, cpoll_fd, event_fd, fd;
    bool thread_running, btdriver_state;
    pthread_t thread_socket_id, thread_uart_id, thread_coex_id;
} vnd_userial;
static struct { int fd; void (*read_ready)(void); } rtk_socket_object, rtk_coex_object;
static int calls, failed_call, protocol, services;
static void roc_start_protocol(void) { assert(!protocol); protocol++; }
static void roc_stop_protocol(void) { assert(protocol == 1); protocol--; }
static void RTK_btservice_init(void) { services++; }
static void userial_recv_H4_rawdata(void) {}
static void userial_coex_handler(void) {}
static void userial_send_close_signal(void) {}
static void *worker(void *arg) { return arg; }
#define userial_recv_socket_thread worker
#define userial_recv_uart_thread worker
#define userial_coex_thread worker
#define ALOGE(...)
#define socketpair(...) (++calls == failed_call ? -1 : socketpair(__VA_ARGS__))
#define epoll_create1(...) (++calls == failed_call ? -1 : epoll_create1(__VA_ARGS__))
#define eventfd(...) (++calls == failed_call ? -1 : eventfd(__VA_ARGS__))
#define epoll_ctl(...) (++calls == failed_call ? -1 : epoll_ctl(__VA_ARGS__))
#define pthread_create(...) (++calls == failed_call ? 1 : pthread_create(__VA_ARGS__))
#include "h700_socket.inc"

static int fd_count(void) {
    int count = 0;
    DIR *dir = opendir("/proc/self/fd");
    assert(dir);
    while (readdir(dir)) ++count;
    closedir(dir);
    return count;
}

int main(void) {
    int baseline = fd_count();
    for (failed_call = 1; failed_call <= 12; ++failed_call) {
        calls = 0;
        vnd_userial.fd = open("/dev/null", O_RDWR);
        assert(vnd_userial.fd >= 0 && userial_socket_open() < 0);
        roc_abort_open();
        assert(fd_count() == baseline && !protocol && !services && !vnd_userial.thread_running);
    }
    calls = 0;
    assert(userial_socket_open() >= 0 && calls == 12 && services == 1 && protocol == 1);
    assert(!pthread_join(vnd_userial.thread_socket_id, NULL));
    assert(!pthread_join(vnd_userial.thread_uart_id, NULL));
    assert(!pthread_join(vnd_userial.thread_coex_id, NULL));
    return 0;
}
