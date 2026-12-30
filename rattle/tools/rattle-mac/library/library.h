// SPDX-License-Identifier: Apache-2.0
// What the C files of one Rattle library share with each other and with panic.o, which `rattle link --panic-object`
// writes. Nothing here is for the library's users.
#ifndef RATTLE_LIBRARY_H
#define RATTLE_LIBRARY_H

#define HIDDEN __attribute__((visibility("hidden")))

// start.c defines the state, which is NOT_STARTED from the first, so a call that comes before any code of the library's
// has run gets the message too. panic.o's words know NOT_STARTED and FAILED by these numbers.
enum { STARTED = 1, NOT_STARTED, FAILED };
extern HIDDEN _Atomic int rattle_library_state;

// Says on standard error why a call can't work, if that is because the library hasn't started.
HIDDEN void rattle_library_explain(void);
#endif
