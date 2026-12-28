// SPDX-License-Identifier: Apache-2.0
// crowded FIRST SECOND: maps 40 GB, then opens two libraries with dlopen and starts them. Their images and main
// stacks then have to find a place above that much.
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>

int main(int count, char **args) {
    if (count != 3) return 1;
    // One GB at a time, so that no smaller hole is left below for what is loaded afterwards.
    for (int i = 0; i < 40; i++)
        if (mmap(NULL, 1ul << 30, PROT_NONE, MAP_PRIVATE | MAP_ANON, -1, 0) == MAP_FAILED) return 2;
    for (int i = 1; i < 3; i++) {
        void *library = dlopen(args[i], RTLD_NOW | RTLD_LOCAL);
        if (!library) return 3;
        int (*init)(void) = (int (*)(void))dlsym(library, "rattle_library_init");
        uint64_t (*add)(uint64_t) = (uint64_t (*)(uint64_t))dlsym(library, i == 1 ? "first_add" : "second_add");
        if (!init || !add || init() || add(1) != (i == 1 ? 2 : 101)) return 4;
    }
    puts("ok");
    return 0;
}
