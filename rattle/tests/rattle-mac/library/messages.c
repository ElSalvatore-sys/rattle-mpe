// SPDX-License-Identifier: Apache-2.0
// What a library says on standard error when a call reaches it and its runtime hasn't started or has failed to start,
// compared byte for byte, and that the process ends by the trap.
#include "rattle.h"
#include <assert.h>
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>

// What the panic routine of a library jumps to.
extern _Noreturn void rattle_library_panic(void);

static int refuse_threads;

// In front of libSystem's, for the library in this file.
int pthread_create(pthread_t *thread, const pthread_attr_t *attr, void *(*entry)(void *), void *argument) {
    if (refuse_threads) return EAGAIN;
    int (*real)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *) = dlsym(RTLD_NEXT, "pthread_create");
    return real(thread, attr, entry, argument);
}

static void check(int failed, const char *expected) {
    int ends[2];
    assert(!pipe(ends));
    pid_t child = fork();
    assert(child >= 0);
    if (!child) {
        assert(dup2(ends[1], STDERR_FILENO) == STDERR_FILENO);
        if (failed) {
            refuse_threads = 1;
            if (rattle_library_init() != EAGAIN) _exit(2);
        }
        rattle_library_panic();
    }
    close(ends[1]);
    char got[8192];
    size_t length = 0;
    ssize_t count;
    while ((count = read(ends[0], got + length, sizeof got - length)) > 0) length += (size_t)count;
    close(ends[0]);
    int status;
    assert(waitpid(child, &status, 0) == child);
    if (!WIFSIGNALED(status) || WTERMSIG(status) != SIGILL) {
        fprintf(stderr, "the call ended with status %d\n", status);
        assert(0);
    }
    if (length != strlen(expected) || memcmp(got, expected, length)) {
        fprintf(stderr, "said [%.*s], expected [%s]\n", (int)length, got, expected);
        assert(0);
    }
}

static void check_before_anything(void);

// The first constructor that runs, since this file is the first that is linked: no code of the library's has run.
__attribute__((constructor)) static void early(void) {
    check_before_anything();
}

static void check_before_anything(void) {
    Dl_info info;
    assert(dladdr((const void *)&check, &info));
    char expected[4096];
    snprintf(expected, sizeof expected,
             "rattle: %s was called before its runtime was started: call rattle_library_init() first, and check that it returns 0\n",
             info.dli_fname);
    check(0, expected);
}

// A path of more than 1024 bytes is cut to 1024, and the message is still written at once: a datagram socket gets
// one datagram. In front of libSystem's `dladdr`, for the library in this file.
static const char *long_path;

int dladdr(const void *address, Dl_info *info) {
    int (*real)(const void *, Dl_info *) = dlsym(RTLD_NEXT, "dladdr");
    int found = real(address, info);
    if (found && long_path) info->dli_fname = long_path;
    return found;
}

static void check_long(void) {
    static char path[1500];
    memset(path, 'x', sizeof path - 1);
    int ends[2];
    assert(!socketpair(AF_UNIX, SOCK_DGRAM, 0, ends));
    int room = 65536;
    assert(!setsockopt(ends[0], SOL_SOCKET, SO_SNDBUF, &room, sizeof room));
    assert(!setsockopt(ends[1], SOL_SOCKET, SO_RCVBUF, &room, sizeof room));
    pid_t child = fork();
    assert(child >= 0);
    if (!child) {
        assert(dup2(ends[0], STDERR_FILENO) == STDERR_FILENO);
        long_path = path;
        rattle_library_panic();
    }
    int status;
    assert(waitpid(child, &status, 0) == child);
    assert(WIFSIGNALED(status) && WTERMSIG(status) == SIGILL);
    char expected[4096], got[8192];
    snprintf(expected, sizeof expected,
             "rattle: %.1024s was called before its runtime was started: call rattle_library_init() first, and check that it returns 0\n",
             path);
    ssize_t count = recv(ends[1], got, sizeof got, MSG_DONTWAIT);
    assert(count == (ssize_t)strlen(expected) && !memcmp(got, expected, (size_t)count));
    assert(recv(ends[1], got, sizeof got, MSG_DONTWAIT) < 0);
    close(ends[0]);
    close(ends[1]);
}

int main(void) {
    check_long();
    Dl_info info;
    assert(dladdr((const void *)&check, &info));
    char expected[4096];
    snprintf(expected, sizeof expected,
             "rattle: %s was called before its runtime was started: call rattle_library_init() first, and check that it returns 0\n",
             info.dli_fname);
    check(0, expected);
    snprintf(expected, sizeof expected,
             "rattle: the runtime of %s failed to start: %s\n"
             "rattle: %s was called, but its runtime failed to start: rattle_library_init() returned an error\n",
             info.dli_fname, strerror(EAGAIN), info.dli_fname);
    check(1, expected);
}
