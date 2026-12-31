/*
 * Power Switch 16: the logic without registers, so it can be tested on a PC (test/test_power.c).
 * Output 1 is bit 0. Input A feeds outputs 1-8, input B outputs 9-16.
 */
#ifndef POWER_H
#define POWER_H
#include <stdint.h>

/* ---- check value: CRC-8, polynomial 0x07, start 0 ("123456789" gives 0xF4) ---- */
static uint8_t crc8(uint8_t c, const uint8_t *p, uint8_t n)
{
    while (n--) {
        c ^= *p++;
        for (uint8_t i = 0; i < 8; i++) c = (uint8_t)((c & 0x80) ? (c << 1) ^ 0x07 : c << 1);
    }
    return c;
}

/* ---- settings ---- */
enum { SET_DELAY = 0, SET_RESTORE = 1, SET_BOOT = 2, SET_LIMIT = 3, SET_N = 4 };
enum { RESTORE_OFF = 0, RESTORE_LAST = 1, RESTORE_ALL = 2 };
static const uint8_t set_default[SET_N] = {10, RESTORE_LAST, 5, 140};   /* 1.0 s, last state, 5 s, 14.0 A */
static uint8_t setting_ok(uint8_t i, uint8_t v)
{
    switch (i) {
    case SET_DELAY:   return v >= 2 && v <= 100;      /* 0.1 s steps between two outputs */
    case SET_RESTORE: return v <= RESTORE_ALL;
    case SET_BOOT:    return 1;                       /* s to wait after power-up */
    case SET_LIMIT:   return v >= 10 && v <= 145;     /* 0.1 A: at or above this nothing more is turned on. One output adds 1.3 A. */
    default:          return 0;
    }
}

/* ---- what is kept in the EEPROM: a ring of records, so the wear is spread and a write that is cut off
 *      by a power failure leaves the record before it in place ---- */
#define REC_LEN 8                                     /* seq, wanted low, wanted high, 4 settings, check */
#define REC_N   32
static void rec_make(uint8_t *r, uint8_t seq, uint16_t wanted, const uint8_t *set)
{
    r[0] = seq; r[1] = (uint8_t)wanted; r[2] = (uint8_t)(wanted >> 8);
    for (uint8_t i = 0; i < SET_N; i++) r[3 + i] = set[i];
    r[7] = crc8(0x5A, r, 7);                          /* start 0x5A: neither all 0x00 nor all 0xFF is valid */
}
static uint8_t rec_ok(const uint8_t *r)
{
    if (crc8(0x5A, r, 7) != r[7]) return 0;
    for (uint8_t i = 0; i < SET_N; i++) if (!setting_ok(i, r[3 + i])) return 0;
    return 1;
}
/* slot of the newest good record, or -1 */
static int8_t rec_newest(const uint8_t *ee)
{
    int8_t best = -1;
    for (uint8_t i = 0; i < REC_N; i++) {
        const uint8_t *r = ee + (uint16_t)i * REC_LEN;
        if (rec_ok(r) && (best < 0 || (int8_t)(r[0] - ee[(uint16_t)best * REC_LEN]) > 0)) best = (int8_t)i;
    }
    return best;
}

/* ---- the outputs ---- */
#define V24_ON_MV   20000u                            /* the relays need 18 V to pull in */
#define V24_GONE_MV 14000u                            /* below this they may have let go: start again, one by one */
enum { RISE_UNKNOWN = 0xFF };
struct pw {
    uint16_t wanted, on, cyc;                         /* asked for; relay has power; off for a power cycle */
    uint32_t next_on;                                 /* earliest time for the next one */
    uint32_t due[16];                                 /* end of the power cycle */
    uint8_t set[SET_N];
    uint8_t blocked;                                  /* bit 0/1: input A/B is at its limit and something waits */
    uint8_t board;                                    /* 0 = first, for the turns of linked boards */
    uint8_t gone;                                     /* 24 V has been away */
    uint8_t last;                                     /* output turned on last, 0 = none */
    uint16_t before;                                  /* current of its input just before, mA */
    uint8_t rise[16];                                 /* rise of the input current, 10 mA steps, 0xFF = not known */
};
static uint8_t reached(uint32_t now, uint32_t t) { return (int32_t)(now - t) >= 0; }

/* a linked board waits until the boards before it have had time for all their outputs */
static uint32_t pw_turn(const struct pw *p) { return (uint32_t)p->board * 16u * p->set[SET_DELAY] * 100u; }

static void pw_init(struct pw *p, uint32_t now, uint8_t board, const uint8_t *rec)
{
    for (uint8_t i = 0; i < SET_N; i++) p->set[i] = rec ? rec[3 + i] : set_default[i];
    p->wanted = 0;
    if (rec && p->set[SET_RESTORE] == RESTORE_LAST) p->wanted = (uint16_t)(rec[1] | (rec[2] << 8));
    if (rec && p->set[SET_RESTORE] == RESTORE_ALL) p->wanted = 0xFFFF;
    p->on = p->cyc = 0; p->blocked = p->gone = p->last = 0; p->before = 0;
    for (uint8_t i = 0; i < 16; i++) { p->due[i] = 0; p->rise[i] = RISE_UNKNOWN; }
    p->board = board;
    p->next_on = now + p->set[SET_BOOT] * 1000UL + pw_turn(p);
}

/* Call often. ma[]: current of input A and B. ready: the relay drivers have been checked. Returns p->on. */
static uint16_t pw_step(struct pw *p, uint32_t now, uint16_t v24, const uint16_t *ma, uint8_t ready)
{
    const uint16_t delay = (uint16_t)(p->set[SET_DELAY] * 100u);
    if (v24 < V24_GONE_MV || !ready) {
        p->on = 0; p->gone = 1; p->last = 0;
        if (reached(now, p->next_on)) p->next_on = now;
        return 0;
    }
    if (p->gone && v24 >= V24_ON_MV) {                /* back: 1 s to settle, then one by one, linked boards in turn */
        const uint32_t t = now + 1000 + pw_turn(p);
        p->gone = 0;
        if (reached(t, p->next_on)) p->next_on = t;
    }
    for (uint8_t i = 0; i < 16; i++) if (((p->cyc >> i) & 1) && reached(now, p->due[i])) p->cyc &= (uint16_t)~(1u << i);
    p->on &= p->wanted & (uint16_t)~p->cyc;           /* off is at once */
    if (p->last && !((p->on >> (p->last - 1)) & 1)) p->last = 0;

    p->blocked = 0;
    uint16_t todo = p->wanted & (uint16_t)~p->cyc & (uint16_t)~p->on;
    for (uint8_t b = 0; b < 2; b++) if ((todo & (b ? 0xFF00u : 0x00FFu)) && ma[b] >= p->set[SET_LIMIT] * 100u) p->blocked |= (uint8_t)(1 << b);
    if (!reached(now, p->next_on)) return p->on;
    if (p->last) {                                    /* the one before has settled: how much did it add? */
        uint8_t i = (uint8_t)(p->last - 1);
        uint16_t a = ma[i >> 3], d = a > p->before ? (uint16_t)((a - p->before) / 10) : 0;
        p->rise[i] = delay >= 800 ? (d > 254 ? 254 : (uint8_t)d) : RISE_UNKNOWN;
        p->last = 0;
    }
    p->next_on = now;                                 /* keep it fresh: an old time would seem to lie ahead after 25 days */
    if (p->gone || v24 < V24_ON_MV) return p->on;
    for (uint8_t i = 0; i < 16; i++) {
        if (!((todo >> i) & 1) || ((p->blocked >> (i >> 3)) & 1)) continue;
        p->on |= (uint16_t)(1u << i);
        p->last = (uint8_t)(i + 1); p->before = ma[i >> 3]; p->rise[i] = RISE_UNKNOWN;
        p->next_on = now + delay;
        break;
    }
    return p->on;
}

/* ---- commands: op, mask low, mask high, argument, check over the board's address and these four ---- */
#define FRAME_LEN 5
enum { OP_ON = 1, OP_OFF = 2, OP_CYCLE = 3, OP_SET = 4, OP_BLINK = 5 };
enum { RES_NONE = 0, RES_OK = 1, RES_CHECK = 2, RES_VALUE = 3 };
static uint8_t pw_command(struct pw *p, uint32_t now, uint8_t addr, const uint8_t *f, uint8_t *blink_s)
{
    if (crc8(crc8(0, &addr, 1), f, FRAME_LEN - 1) != f[FRAME_LEN - 1]) return RES_CHECK;
    uint16_t m = (uint16_t)(f[1] | (f[2] << 8));
    switch (f[0]) {
    case OP_ON:  if (!m) return RES_VALUE; p->wanted |= m; return RES_OK;
    case OP_OFF: if (!m) return RES_VALUE; p->wanted &= (uint16_t)~m; p->cyc &= (uint16_t)~m; return RES_OK;
    case OP_CYCLE:                                    /* only outputs that are to be on; argument: seconds off */
        if (!(m & p->wanted) || f[3] < 2) return RES_VALUE;
        m &= p->wanted;
        for (uint8_t i = 0; i < 16; i++) if ((m >> i) & 1) p->due[i] = now + f[3] * 1000UL;
        p->cyc |= m;
        return RES_OK;
    case OP_SET:                                      /* mask low: which setting, mask high: value */
        if (!setting_ok(f[1], f[2])) return RES_VALUE;
        p->set[f[1]] = f[2];
        return RES_OK;
    case OP_BLINK: *blink_s = f[3]; return RES_OK;
    default: return RES_VALUE;
    }
}

/* ---- shift registers: U4 (outputs 1-8) is first in the chain, and QH drives the first output of each chip ---- */
static uint8_t flip8(uint8_t v)
{
    v = (uint8_t)((v >> 4) | (v << 4));
    v = (uint8_t)(((v & 0xCC) >> 2) | ((v & 0x33) << 2));
    return (uint8_t)(((v & 0xAA) >> 1) | ((v & 0x55) << 1));
}
/* the two bytes in the order they are sent, MSB first: the first one ends up in U5 */
static void chain_bytes(uint16_t on, uint8_t *b) { b[0] = flip8((uint8_t)(on >> 8)); b[1] = flip8((uint8_t)on); }

/* ---- measuring: sums of 4 conversions, 0..4092 for 0..VDD ---- */
#define ADC_MID 2046
static uint32_t isqrt32(uint32_t v)
{
    uint32_t r = 0, b = 1UL << 30;
    while (b > v) b >>= 2;
    while (b) { if (v >= r + b) { v -= r + b; r = (r >> 1) + b; } else r >>= 1; b >>= 2; }
    return r;
}
/* RMS of the alternating part in mA. 2000:1 into 100 ohm: 1 V is 20 A. sum and sq: of (sample - ADC_MID). */
static uint16_t rms_ma(int32_t sum, uint32_t sq, uint16_t n, uint16_t vdd)
{
    uint32_t a = (uint32_t)(sum < 0 ? -sum : sum), q = a / n, m = a % n;
    uint32_t dc = q * q * n + 2 * q * m + m * m / n;  /* sum * sum / n, without 64 bits */
    uint32_t d = sq > dc ? sq - dc : 0;
    uint32_t s16 = isqrt32(((d / n) << 8) + ((d % n) << 8) / n);   /* 16 x the RMS in counts; d / n is below 2^22 */
    return (uint16_t)((s16 * vdd / 4092u * 20u) / 16u);
}
static uint16_t vdd_mv(uint16_t ref) { return ref ? (uint16_t)(2500UL * 4092UL / ref) : 0; }                       /* reading of the 2.5 V reference */
static uint16_t v24_mv(uint16_t s, uint16_t vdd) { return (uint16_t)((uint32_t)s * vdd / 4092UL * 1047UL / 47UL); }   /* 100k / 4.7k */

/* ---- registers for the Pi (16-bit values: low byte first) ---- */
enum {
    REG_WHO = 0x00, REG_FW = 0x01, REG_BOARD = 0x02, REG_STATUS = 0x03,
    REG_WANTED = 0x04, REG_ON = 0x06, REG_CYC = 0x08,
    REG_IA = 0x0A, REG_IB = 0x0C, REG_V24 = 0x0E, REG_UPTIME = 0x10,
    REG_CMD_N = 0x14,                                 /* counts every command frame that came in */
    REG_CMD_RES = 0x15,                               /* RES_* of the last one */
    REG_RESET_CAUSE = 0x16, REG_CHAIN_ERR = 0x17,     /* number of times the drivers read back wrong */
    REG_SET = 0x18,                                   /* the four settings */
    REG_VDD = 0x1C, REG_MODEL = 0x1E,                 /* 32: this is one half of a Power Switch 32. 0 on a Power Switch 16 */
    REG_RISE = 0x20, REG_UID = 0x30, REG_COUNT = 0x3A,
    REG_FRAME = 0x40                                  /* W: FRAME_LEN bytes in one write */
};
enum {
    ST_V24_LOW = 0x01, ST_CHAIN = 0x02, ST_LIMIT_A = 0x04, ST_LIMIT_B = 0x08, ST_WAITING = 0x10,
    ST_NO_MEMORY = 0x20                               /* started without a saved state (new, or after programming) */
};

/* ---- the I2C side, one call per bus event ---- */
struct i2c { uint8_t ptr, first, buf, busy, got, ready; uint8_t in[FRAME_LEN], frame[FRAME_LEN]; };
/* a frame counts only when the write ended right after it */
static void i2c_end(volatile struct i2c *b)
{
    if (b->got == FRAME_LEN && !b->ready) {
        for (uint8_t i = 0; i < FRAME_LEN; i++) b->frame[i] = b->in[i];
        b->ready = 1;
    }
    b->got = 0; b->busy = 0;
}
/* start or repeated start: also ends a write before it */
static void i2c_begin(volatile struct i2c *b, uint8_t active) { i2c_end(b); b->buf = active; b->busy = 1; b->first = 1; b->got = 0; }
static void i2c_got(volatile struct i2c *b, uint8_t v)
{
    if (b->first) { b->ptr = v; b->first = 0; return; }
    if (b->ptr == (uint8_t)(REG_FRAME + b->got) && b->got < FRAME_LEN) b->in[b->got++] = v;
    else b->got = 0xFF;                               /* wrong place or too long: not a command */
    b->ptr++;
}
#endif
