// SPDX-License-Identifier: Apache-2.0
// hint: asks mmap for pages at addresses inside a mapping that is there, as the start of a program asks at a hint.
// The mapping is neither moved nor replaced, and the new pages are others, of zeros. The proofs assume this of macOS
// (logic/darwin/src/Mmap.antt).
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>

int main(void) {
    size_t size = 1 << 23;
    unsigned char *old = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (old == MAP_FAILED) return 1;
    memset(old, 0x5a, size);
    size_t places[] = {0, 16384, size / 2, size - 16384};
    for (int i = 0; i < 4; i++) {
        unsigned char *new = mmap(old + places[i], size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
        if (new == MAP_FAILED || (new < old + size && old < new + size) || new[0] || new[size - 1]) return 2;
        memset(new, 1, size);
    }
    for (size_t at = 0; at < size; at++)
        if (old[at] != 0x5a) return 3;
    puts("ok");
    return 0;
}
