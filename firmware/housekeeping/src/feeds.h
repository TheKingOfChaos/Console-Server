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
#define PA7_OPEN_SUM    15200u   /* 16-sample ADC sum, 2.5 V ref: with the pull-up on, an open PA7 (Rev B/C)
                                  * reads full scale (16368); Rev D's 2.2k holds it below 2.1 V */
#define OPT_U35         0x01     /* USERROW byte 1: fitted options */
#define OPT_FEEDS       0x02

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

/* a marked board says so itself; a blank USERROW goes by what PA7 looks like */
static inline uint8_t feeds_fitted(uint8_t marked, uint8_t options, uint8_t pa7_loaded)
{
    return marked ? (options & OPT_FEEDS) != 0 : pa7_loaded;
}
/* The mark wins. Without one: only Rev D loads PA7, and U35 came with Rev C. Neither is reported as 0,
 * not 'B': a Rev C whose U35 is dead looks the same. */
static inline uint8_t board_rev(uint8_t marked, uint8_t pa7_loaded, uint8_t u35_seen)
{
    return marked ? marked : pa7_loaded ? 'D' : u35_seen ? 'C' : 0;
}
#endif
