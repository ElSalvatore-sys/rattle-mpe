// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

// For declared-refused.sh: eight integers of different widths, each a digit of the answer in its own place, put by
// dyld in the place of libSystem's getegid.
#include <stdint.h>
#include <unistd.h>

static int64_t order(uint8_t a, uint16_t b, uint32_t c, uint64_t d, int8_t e, int16_t f, int32_t g, int64_t h) {
    int64_t all[8] = {a, b, c, (int64_t)d, e, f, g, h};
    int64_t sum = 0;
    for (int i = 7; i >= 0; i--) sum = sum * 100 + all[i];
    return sum;
}

__attribute__((used, section("__DATA,__interpose"))) static const struct {
    const void *with;
    const void *of;
} interpose = {(const void *)order, (const void *)getegid};
