// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

// For declared-refused.sh: functions of references to integers of several widths, to a `bool`, to arrays and to slices,
// put by dyld in the place of functions of libSystem that std doesn't call. Each takes its arguments as a C function
// with these pointers does, so the answer and what the program reads afterwards show what C was given.
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <unistd.h>

// `&[u8; 4]`, `&u32`, `&i16`, `&bool`.
static uint64_t look(const uint8_t *a, const uint32_t *b, const int16_t *c, const bool *d) {
    uint64_t digits = a[0] * 1000u + a[1] * 100u + a[2] * 10u + a[3];
    return digits * 100000000u + (*b % 10000u) * 10000u + (uint64_t)(-*c) * 10u + (*d ? 1u : 0u);
}

// `&mut u32`, `&mut [u16; 3]`, `&mut [u8; 2]`.
static void change(uint32_t *x, uint16_t *a, uint8_t *y) {
    *x += 1000000u;
    uint16_t first = a[0];
    a[0] = a[2];
    a[2] = first;
    uint8_t byte = y[0];
    y[0] = y[1];
    y[1] = byte;
}

// `&mut [u32]` and `&[u32]`: the lengths are numbers of elements.
static size_t copy_words(uint32_t *to, size_t room, const uint32_t *from, size_t length) {
    size_t count = length < room ? length : room;
    for (size_t i = 0; i < count; i++) to[i] = from[i];
    return count;
}

// `&mut [i64]` and `&[i16]`: adds the sum of the second to each of the first.
static size_t add_sum(int64_t *s, size_t n, const int16_t *t, size_t m) {
    int64_t sum = 0;
    for (size_t i = 0; i < m; i++) sum += t[i];
    for (size_t i = 0; i < n; i++) s[i] += sum;
    return n * 100 + m;
}

#define INTERPOSE(name, with, of)                                                                                      \
    __attribute__((used, section("__DATA,__interpose"))) static const struct {                                         \
        const void *with_;                                                                                             \
        const void *of_;                                                                                               \
    } name = {(const void *)with, (const void *)of};

INTERPOSE(interpose_look, look, getegid)
INTERPOSE(interpose_change, change, getppid)
INTERPOSE(interpose_copy, copy_words, getpgrp)
INTERPOSE(interpose_add, add_sum, getsid)
