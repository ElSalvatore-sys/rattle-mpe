// SPDX-License-Identifier: Apache-2.0
// The exports that the programs here call. A library's own header declares only the calls that start it.
#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
uint64_t first_add(uint64_t);
#ifdef SECOND
uint64_t second_add(uint64_t);
#endif
#ifdef __cplusplus
}
#endif
