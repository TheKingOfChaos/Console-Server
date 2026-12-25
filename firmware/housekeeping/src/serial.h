/*
 * The board's serial number: TKOC-<revision>-<4 digits>, as written on the board (fw 0x07).
 * It can be set once. After that this firmware refuses every other number; a firmware update keeps it.
 * No register access in here, so test/test_hub.c can run it on a PC (`make test`).
 *
 * USERROW bytes 3..6: revision letter ('C' = C1, no plain Rev C was built), number low, number high, check.
 */
#ifndef SERIAL_H
#define SERIAL_H
#include <stdint.h>

#define UR_SERIAL  3
#define SERIAL_LEN 4
#define SERIAL_MAX 9999

static uint8_t serial_check(const uint8_t *b) { return (uint8_t)~(b[0] ^ b[1] ^ b[2]); }

/* the number in these USERROW bytes, 0 = none (blank or damaged) */
static uint16_t serial_get(const uint8_t *b)
{
    uint16_t n = (uint16_t)(b[1] | (uint16_t)(b[2] << 8));
    return b[0] >= 'A' && b[0] <= 'Z' && n >= 1 && n <= SERIAL_MAX && b[3] == serial_check(b) ? n : 0;
}
/* Fill new_ with the bytes to store. Returns 0 if that is not allowed: there already is a number, the
 * revision is not certain, or the number is out of range. */
static uint8_t serial_make(const uint8_t *old, uint8_t rev, uint8_t rev_wrong, uint16_t n, uint8_t *new_)
{
    if (serial_get(old) || rev_wrong || rev < 'A' || rev > 'Z' || n < 1 || n > SERIAL_MAX) return 0;
    new_[0] = rev;
    new_[1] = (uint8_t)n;
    new_[2] = (uint8_t)(n >> 8);
    new_[3] = serial_check(new_);
    return 1;
}
#endif
