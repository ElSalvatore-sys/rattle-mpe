// SPDX-License-Identifier: Apache-2.0
// Inserted into a program: answers the start's request for the main stack, at its hint of 1 TiB, with pages of the
// program's own image, which is below every library's.
#include <dlfcn.h>
#include <sys/mman.h>

static void *answers(void *address, size_t size, int protection, int flags, int file, off_t offset) {
    if (address != (void *)(1ul << 40)) return mmap(address, size, protection, flags, file, offset);
    void *low = dlsym(RTLD_MAIN_ONLY, "low_pages");
    return low ? low : MAP_FAILED;
}
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *new, *old; } swap = {
    (const void *)answers, (const void *)mmap};
