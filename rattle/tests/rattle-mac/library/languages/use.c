// SPDX-License-Identifier: Apache-2.0
// use [all|own|mixed|threads|none|other]: C and C++, linked. `-DSECOND` uses the second library too.
#include "exports.h"
#include "first.h"
#ifdef SECOND
#include "second.h"
#endif
#include <pthread.h>
#include <stdio.h>
#include <string.h>

static void *start(void *turn) {
    long n = (long)turn;
    int status = n % 2 ? first_library_init() : rattle_library_init();
#ifdef SECOND
    if (!status) status = n % 4 < 2 ? second_library_init() : rattle_library_init();
#endif
    return (void *)(long)status;
}

int main(int count, char **args) {
    const char *how = count > 1 ? args[1] : "all";
    int status = 0;
    if (!strcmp(how, "all")) {
        status = rattle_library_init();
    } else if (!strcmp(how, "own")) {
#ifdef SECOND
        status = second_library_init();
#endif
        if (!status) status = first_library_init();
    } else if (!strcmp(how, "mixed")) {
        status = first_library_init();
        if (!status) status = rattle_library_init();
        if (!status) status = first_library_init();
#ifdef SECOND
        if (!status) status = second_library_init();
#endif
    } else if (!strcmp(how, "threads")) {
        pthread_t threads[8];
        for (long n = 0; n < 8; n++)
            if (pthread_create(&threads[n], NULL, start, (void *)n)) return 3;
        for (long n = 0; n < 8; n++) {
            void *answer;
            if (pthread_join(threads[n], &answer) || answer) return 2;
        }
    } else if (!strcmp(how, "other")) {
        // Starts the first alone, so a call into the second says what is missing.
        status = first_library_init();
    }
    if (status) return 2;
    if (first_add(41) != 42) return 1;
#ifdef SECOND
    if (second_add(1) != 101) return 1;
#endif
    puts("ok");
    return 0;
}
