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

int main(void) {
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
