// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

// For declared-refused.sh: a function of two slices with an integer between them, put by dyld in the place of a function
// of libSystem that std doesn't call. It reads the bytes that each length says, and the answer has them all in order.
#include <stddef.h>
#include <stdint.h>
#include <unistd.h>

static uint64_t in_order(const uint8_t *a, size_t a_length, uint8_t between, const uint8_t *b, size_t b_length) {
    uint64_t total = 0;
    for (size_t i = 0; i < a_length; i++) total = total * 100 + a[i];
    total = total * 100 + between;
    for (size_t i = 0; i < b_length; i++) total = total * 100 + b[i];
    return total;
}

__attribute__((used, section("__DATA,__interpose"))) static const struct {
    const void *replacement, *replacee;
} interpose[] = {{(const void *)in_order, (const void *)getegid}};
