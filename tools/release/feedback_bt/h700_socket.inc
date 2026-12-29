/* Same H4 socket and H5 UART transport as Realtek's userial_socket_open.
 * Do all fd setup before starting the receive threads. Failure must not
 * leave a timer or thread using code from a vendor library about to unload. */
static int roc_epoll_add(int pollfd, int fd, void *object) {
    struct epoll_event ev = {0};
    ev.events = EPOLLIN | EPOLLHUP | EPOLLRDHUP | EPOLLERR;
    ev.data.ptr = object;
    return epoll_ctl(pollfd, EPOLL_CTL_ADD, fd, &ev);
}

static void roc_drop_fd(int *fd) {
    if (*fd >= 0) close(*fd);
    *fd = -1;
}

void roc_abort_open(void) {
    roc_drop_fd(&vnd_userial.fd);
    vnd_userial.btdriver_state = false;
}

int userial_socket_open(void) {
    int socket_started = 0, uart_started = 0;
    vnd_userial.uart_fd[0] = vnd_userial.uart_fd[1] = -1;
    vnd_userial.signal_fd[0] = vnd_userial.signal_fd[1] = -1;
    vnd_userial.epoll_fd = vnd_userial.cpoll_fd = vnd_userial.event_fd = -1;
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, vnd_userial.uart_fd) ||
        socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, vnd_userial.signal_fd))
        goto failed;
    vnd_userial.epoll_fd = epoll_create1(EPOLL_CLOEXEC);
    vnd_userial.cpoll_fd = epoll_create1(EPOLL_CLOEXEC);
    vnd_userial.event_fd = eventfd(10, EFD_NONBLOCK | EFD_CLOEXEC);
    if (vnd_userial.epoll_fd < 0 || vnd_userial.cpoll_fd < 0 || vnd_userial.event_fd < 0)
        goto failed;
    rtk_socket_object.fd = vnd_userial.uart_fd[1];
    rtk_socket_object.read_ready = userial_recv_H4_rawdata;
    rtk_coex_object.fd = vnd_userial.event_fd;
    rtk_coex_object.read_ready = userial_coex_handler;
    if (roc_epoll_add(vnd_userial.epoll_fd, rtk_socket_object.fd, &rtk_socket_object) ||
        roc_epoll_add(vnd_userial.epoll_fd, vnd_userial.signal_fd[1], NULL) ||
        roc_epoll_add(vnd_userial.cpoll_fd, rtk_coex_object.fd, &rtk_coex_object) ||
        roc_epoll_add(vnd_userial.cpoll_fd, vnd_userial.signal_fd[1], NULL))
        goto failed;

    roc_start_protocol();
    vnd_userial.thread_running = true;
    if (pthread_create(&vnd_userial.thread_socket_id, NULL, userial_recv_socket_thread, NULL))
        goto started;
    socket_started = 1;
    if (pthread_create(&vnd_userial.thread_uart_id, NULL, userial_recv_uart_thread, NULL))
        goto started;
    uart_started = 1;
    if (pthread_create(&vnd_userial.thread_coex_id, NULL, userial_coex_thread, NULL))
        goto started;
    RTK_btservice_init();
    return vnd_userial.uart_fd[0];

started:
    vnd_userial.thread_running = false;
    userial_send_close_signal();
    if (uart_started) pthread_join(vnd_userial.thread_uart_id, NULL);
    if (socket_started) pthread_join(vnd_userial.thread_socket_id, NULL);
    roc_stop_protocol();
failed:
    ALOGE("H700: H5 socket setup failed");
    roc_drop_fd(&vnd_userial.event_fd);
    roc_drop_fd(&vnd_userial.cpoll_fd);
    roc_drop_fd(&vnd_userial.epoll_fd);
    for (int i = 0; i < 2; i++) {
        roc_drop_fd(&vnd_userial.uart_fd[i]);
        roc_drop_fd(&vnd_userial.signal_fd[i]);
    }
    return -1;
}
