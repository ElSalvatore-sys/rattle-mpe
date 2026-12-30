// SPDX-License-Identifier: Apache-2.0
// Two Rattle dylibs in one process, each with its own runtime.
#include <assert.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <unistd.h>

typedef uint64_t sum_fn(uint64_t);
static _Atomic int stop;
static _Atomic unsigned long rounds;

// Each round is in the library's code, and so are the threads that it spawns.
static void *busy(void *sum) {
    while (!stop) {
        assert(((sum_fn *)sum)(10) == 45);
        rounds++;
    }
    return NULL;
}

static void wait_for(unsigned long count) {
    while (rounds < count) usleep(1000);
}

int main(int argc, char **argv) {
    assert(argc == 3);
    void *libraries[2];
    for (int i = 0; i < 2; i++) {
        libraries[i] = dlopen(argv[i + 1], RTLD_NOW | RTLD_LOCAL);
        assert(libraries[i]);
        int (*start)(void) = (int (*)(void))dlsym(libraries[i], "rattle_library_init");
        assert(start && start() == 0);
    }
    uint64_t (*sum)(uint64_t) = (uint64_t (*)(uint64_t))dlsym(libraries[0], "kit_spawn_sum");
    assert(sum && sum(10) == 45);
    // The runtime's threads are still there, so the code has to be too: dlclose while threads run it.
    pthread_t thread;
    assert(!pthread_create(&thread, NULL, busy, (void *)sum));
    wait_for(10);
    assert(dlclose(libraries[0]) == 0 && dlclose(libraries[1]) == 0);
    wait_for(rounds + 100);
    stop = 1;
    assert(!pthread_join(thread, NULL));
    // Neither library was unloaded.
    for (int i = 0; i < 2; i++) assert(dlopen(argv[i + 1], RTLD_NOW | RTLD_NOLOAD));
    assert(sum(10) == 45);
}
