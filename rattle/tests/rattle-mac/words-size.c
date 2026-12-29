// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

// For declared-refused.sh: functions of `usize`, `isize` and without an answer, put by dyld in the place of functions of
// libSystem that std doesn't call.
#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>
#include <unistd.h>

// All 64 bits of the argument matter, and so do all of the answer's.
static size_t triple(size_t x) { return x * 3; }

// Takes an `isize` and answers nothing.
static void ignore(ptrdiff_t x) { (void)x; }

#define INTERPOSE(name, with, of)                                                                                      \
    __attribute__((used, section("__DATA,__interpose"))) static const struct {                                         \
        const void *with_;                                                                                             \
        const void *of_;                                                                                               \
    } name = {(const void *)with, (const void *)of};

INTERPOSE(interpose_triple, triple, getegid)
INTERPOSE(interpose_ignore, ignore, getppid)
