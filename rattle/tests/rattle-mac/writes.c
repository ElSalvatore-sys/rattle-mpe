// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

// For declared-refused.sh: two functions that write a `&mut [u8]`, put by dyld in the place of functions of libSystem
// that std doesn't call. `reverse` turns the bytes around where they are; `copy` is a plain loop from one slice to
// another, which answers with how many bytes it copied.
#include <stddef.h>
#include <stdint.h>
#include <unistd.h>

static void reverse(uint8_t *s, size_t length) {
    for (size_t i = 0; i < length / 2; i++) {
        uint8_t byte = s[i];
        s[i] = s[length - 1 - i];
        s[length - 1 - i] = byte;
    }
}

static size_t copy(uint8_t *to, size_t room, const uint8_t *from, size_t length) {
    size_t count = length < room ? length : room;
    for (size_t i = 0; i < count; i++) to[i] = from[i];
    return count;
}

__attribute__((used, section("__DATA,__interpose"))) static const struct {
    const void *replacement, *replacee;
} interpose[] = {{(const void *)reverse, (const void *)getegid}, {(const void *)copy, (const void *)getppid}};
