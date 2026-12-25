/*
 * Rev D dual 24 V feed: which supplies are alive, and telling board revisions apart.
 * Pure logic without any register access, so test/test_feeds.c can run it on a PC (`make test`).
 *
 * FEED_SENSE (PA7) is a weighted sum of the two fused feeds: 100k from A, 47k from B, 2.2k to GND.
 * It is compared with the board's own +24V (plus the drop of the feed diode and Q2), so neither the
 * supply voltage nor the ADC reference matters: A alone 2.06 %, B alone 4.38 %, both 6.44 %.
 */
#ifndef FEEDS_H
#define FEEDS_H
#include <stdint.h>

#define FEED_A          0x01
#define FEED_B          0x02
#define FEED_DROP_MV    700u     /* feed diode + Q2 */
#define FEED_DEBOUNCE   5        /* equal samples (100 ms apart) before a change counts */
/* The resistor from PA7 to GND is the board ID. 16-sample ADC sums, 2.5 V reference = 16368: */
#define PA7_OPEN_SUM    15200u   /* pull-up on, nothing fitted (Rev B): full scale. Otherwise below 2.1 V */
#define PA7_ID_STEP     4200u    /* rise when the pull-up (20..50k) goes on: Rev C1's 22k 1.0..1.7 V, Rev D's
                                  * 2.2k (R74) at most 0.33 V whatever its feeds add. Threshold 0.64 V */
#define OPT_U35         0x01     /* USERROW byte 1: fitted options */
#define OPT_FEEDS       0x02

enum { PA7_OPEN, PA7_ID_C1, PA7_FEEDS };

struct feeds { uint8_t live, seen, cand, count; };

/* one reading -> FEED_A | FEED_B */
static inline uint8_t feeds_decode(uint16_t sense_mv, uint16_t v24_mv)
{
    uint32_t s = (uint32_t)sense_mv * 10000UL, ref = (uint32_t)v24_mv + FEED_DROP_MV;
    if (s < ref * 103UL) return 0;
    if (s < ref * 322UL) return FEED_A;
    if (s < ref * 541UL) return FEED_B;
    return FEED_A | FEED_B;
}

static inline void feeds_update(struct feeds *f, uint8_t now)
{
    if (now != f->cand) { f->cand = now; f->count = 0; }
    if (f->count < FEED_DEBOUNCE) f->count++;
    if (f->count >= FEED_DEBOUNCE) { f->live = now; f->seen |= now; }
}
/* a supply that was alive since start-up (or since the last clear) is gone */
static inline uint8_t feeds_lost(const struct feeds *f) { return (uint8_t)(f->seen & ~f->live); }

/* what is on PA7, from one reading with the pull-up on and a later one with it off */
static inline uint8_t pa7_decode(uint16_t on, uint16_t off)
{
    if (on >= PA7_OPEN_SUM) return PA7_OPEN;                  /* 'off' floats then: ignored */
    return (on > off && on - off >= PA7_ID_STEP) ? PA7_ID_C1 : PA7_FEEDS;
}

/* The mark wins, otherwise the resistor on PA7 says what the board is. No Rev C was built without the
 * resistor (Rev C1 is the first), so nothing on PA7 means Rev B. */
static inline uint8_t board_rev(uint8_t marked, uint8_t pa7)
{
    return marked ? marked : pa7 == PA7_FEEDS ? 'D' : pa7 == PA7_ID_C1 ? 'C' : 'B';
}
static inline uint8_t feeds_fitted(uint8_t marked, uint8_t options, uint8_t pa7)
{
    return marked ? (options & OPT_FEEDS) != 0 : pa7 == PA7_FEEDS;
}
static inline uint8_t u35_expected(uint8_t marked, uint8_t options, uint8_t pa7)
{
    return marked ? (options & OPT_U35) != 0 : pa7 != PA7_OPEN;
}
/* the mark names another board than the resistor does */
static inline uint8_t mark_wrong(uint8_t marked, uint8_t pa7)
{
    return marked >= 'B' && marked <= 'D' && marked != board_rev(0, pa7);
}
#endif
