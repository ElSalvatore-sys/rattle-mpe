#include <stdint.h>
#include <stdbool.h>
bool narrow(int8_t a, uint16_t b) { return a < 0 && b > 40000; }
uint64_t eight(int8_t a, uint8_t b, int16_t c, uint16_t d, int32_t e, uint32_t f, bool g, int64_t h) {
    return a + 2 * b + 3 * c + 4 * d + 5 * e + 6 * f + 7 * g + 8 * h;
}
