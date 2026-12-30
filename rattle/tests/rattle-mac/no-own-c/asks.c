// SPDX-License-Identifier: Apache-2.0
// A C file that asks for a function of the Mac runtime's C, which no program links.
#include <stdint.h>

int64_t rattle_darwin_wake(uint64_t word, uint64_t count);

int64_t asks_for_our_c(uint64_t word) { return rattle_darwin_wake(word, 1); }
