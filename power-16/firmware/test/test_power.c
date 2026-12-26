/* PC test of power.h:  make test */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../src/power.h"
static int fails, checks;
#define OK(c, ...) do { checks++; if (!(c)) { fails++; printf("FAIL line %d: ", __LINE__); printf(__VA_ARGS__); puts(""); } } while (0)
static struct pw p;
static const uint16_t zero[2] = {0, 0};
static int bits(uint16_t v) { int n = 0; while (v) { n += v & 1; v >>= 1; } return n; }
static uint8_t cmd(uint32_t now, uint8_t op, uint16_t m, uint8_t arg)
{
    uint8_t a = 0x34, b = 0, f[5] = {op, (uint8_t)m, (uint8_t)(m >> 8), arg, 0};
    f[4] = crc8(crc8(0, &a, 1), f, 4);
    return pw_command(&p, now, a, f, &b);
}

static void t_check(void)
{
    OK(crc8(0, (const uint8_t *)"123456789", 9) == 0xF4, "crc");
    pw_init(&p, 0, 0, 0);
    uint8_t a = 0x34, b = 0, f[5] = {OP_ON, 1, 0, 0, 0}, g[5];
    f[4] = crc8(crc8(0, &a, 1), f, 4);
    for (int i = 0; i < 40; i++) for (int j = i; j < 40; j++) {          /* every one or two wrong bits */
        memcpy(g, f, 5); g[i / 8] ^= 1 << (i % 8); if (j != i) g[j / 8] ^= 1 << (j % 8);
        OK(pw_command(&p, 0, a, g, &b) == RES_CHECK && !p.wanted, "wrong bits %d %d taken", i, j);
    }
    OK(pw_command(&p, 0, 0x35, f, &b) == RES_CHECK, "frame for another board taken");
    memset(g, 0, 5); OK(pw_command(&p, 0, a, g, &b) != RES_OK, "all 0 taken");
    memset(g, 0xFF, 5); OK(pw_command(&p, 0, a, g, &b) != RES_OK, "all 1 taken");
    OK(pw_command(&p, 0, a, f, &b) == RES_OK && p.wanted == 1, "good frame");
    OK(cmd(0, OP_CYCLE, 2, 5) == RES_VALUE, "cycle of an output that is off");
    OK(cmd(0, OP_SET, SET_DELAY | 0 << 8, 0) == RES_VALUE, "delay 0"); OK(cmd(0, OP_SET, SET_LIMIT | 200 << 8, 0) == RES_VALUE, "limit 20 A");
}

static void t_i2c(void)
{
    static volatile struct i2c b; const uint8_t f[6] = {1, 2, 3, 4, 5, 6};
    #define W(reg, n) do { i2c_begin(&b, 0); i2c_got(&b, reg); for (int i = 0; i < n; i++) i2c_got(&b, f[i]); } while (0)
    W(REG_FRAME, 5); OK(!b.ready, "before the stop"); i2c_end(&b); OK(b.ready && b.frame[4] == 5, "frame"); b.ready = 0;
    W(REG_FRAME, 4); i2c_end(&b); OK(!b.ready, "too short");
    W(REG_FRAME, 6); i2c_end(&b); OK(!b.ready, "too long");
    W(0x3F, 6); i2c_end(&b); OK(!b.ready, "wrong place"); W(0x00, 5); i2c_end(&b); OK(!b.ready, "other register");
    i2c_begin(&b, 0); i2c_got(&b, 0x41); i2c_end(&b); W(REG_FRAME, 5); i2c_begin(&b, 1); OK(b.ready && b.buf == 1, "repeated start"); b.ready = 0;
    i2c_begin(&b, 0); i2c_got(&b, 0x0A); i2c_end(&b); OK(!b.ready && b.ptr == 0x0A, "pointer only");
}

/* two 74HC595 as they are wired: data goes in at QA and moves to QH; U4 drives outputs 1-8 with QH..QA */
static void t_chain(void)
{
    for (uint32_t on = 0; on < 65536; on++) {
        uint8_t b[2], u4 = 0, u5 = 0; chain_bytes((uint16_t)on, b);          /* bit 0 = QA, bit 7 = QH */
        for (int i = 0; i < 16; i++) { int d = (b[i / 8] >> (7 - i % 8)) & 1; u5 = (uint8_t)(u5 << 1 | u4 >> 7); u4 = (uint8_t)(u4 << 1 | d); }
        uint16_t got = 0;
        for (int k = 0; k < 8; k++) { got |= ((u4 >> (7 - k)) & 1) << k; got |= ((u5 >> (7 - k)) & 1) << (8 + k); }
        if (got != on) { OK(0, "chain %04x gives %04x", on, got); return; }
    }
    OK(1, "chain");
}

static void t_sequence(void)
{
    pw_init(&p, 0, 0, 0); cmd(0, OP_ON, 0xFFFF, 0);
    uint16_t on = 0; uint32_t last = 0; int n = 0;
    for (uint32_t t = 0; t < 30000; t += 7) {
        uint16_t v = pw_step(&p, t, 24000, zero, 1);
        if (v != on) { OK(bits(v ^ on) == 1, "more than one at once"); if (n) OK(t - last >= 1000, "too soon: %u", t - last); else OK(t >= 5000, "before the start delay"); last = t; on = v; n++; }
    }
    OK(on == 0xFFFF && n == 16, "all on");
    cmd(30000, OP_OFF, 0x0101, 0); OK(pw_step(&p, 30000, 24000, zero, 1) == 0xFEFE, "off at once");
    /* a short dip of the 24 V: all off, then one by one */
    OK(pw_step(&p, 31000, 13000, zero, 1) == 0, "24 V gone");
    OK(pw_step(&p, 31100, 17000, zero, 1) == 0 && pw_step(&p, 31200, 24000, zero, 1) == 0 && pw_step(&p, 32100, 24000, zero, 1) == 0, "waits");
    OK(bits(pw_step(&p, 32300, 24000, zero, 1)) == 1, "first one back"); OK(bits(pw_step(&p, 32400, 24000, zero, 1)) == 1, "still one");
    OK(p.wanted == 0xFEFE, "wanted is kept");
    OK(pw_step(&p, 40000, 24000, zero, 0) == 0, "drivers not ready");
    /* power cycle */
    pw_init(&p, 0, 0, 0); cmd(0, OP_ON, 0x0003, 0);
    for (uint32_t t = 0; t < 10000; t += 10) pw_step(&p, t, 24000, zero, 1);
    OK(cmd(10000, OP_CYCLE, 0x0006, 5) == RES_OK && pw_step(&p, 10000, 24000, zero, 1) == 1 && p.wanted == 3, "cycle off");
    OK(pw_step(&p, 14990, 24000, zero, 1) == 1 && pw_step(&p, 15000, 24000, zero, 1) == 3, "cycle back on");
    cmd(20000, OP_CYCLE, 2, 5); cmd(21000, OP_OFF, 2, 0); OK(pw_step(&p, 30000, 24000, zero, 1) == 1, "off during a cycle stays off");
    /* limit: only that input waits */
    uint16_t hot[2] = {14000, 13000};
    pw_init(&p, 0, 0, 0); cmd(0, OP_ON, 0xFFFF, 0);
    for (uint32_t t = 0; t < 30000; t += 10) pw_step(&p, t, 24000, hot, 1);
    OK(p.on == 0xFF00 && p.blocked == 1, "limit on input A: %04x %d", p.on, p.blocked);
    /* rise of the current */
    pw_init(&p, 0, 0, 0); cmd(0, OP_ON, 0x0200, 0); uint16_t m[2] = {500, 1000};
    for (uint32_t t = 0; t < 8000; t += 10) { if (p.on) m[1] = 1350; pw_step(&p, t, 24000, m, 1); }
    OK(p.rise[9] == 35 && p.rise[0] == RISE_UNKNOWN, "rise %d", p.rise[9]);
    /* linked boards do not overlap */
    for (uint8_t b = 0; b < 4; b++) {
        uint32_t first = 0; pw_init(&p, 0, b, 0); cmd(0, OP_ON, 0xFFFF, 0);
        for (uint32_t t = 0; t < 90000 && !first; t += 10) if (pw_step(&p, t, t ? 24000 : 0, zero, t >= 100)) first = t;   /* 24 V not measured yet at 0 */
        OK(first >= 5000 + b * 16000u && first < 5100 + b * 16000u + 1000, "board %d starts at %u", b + 1, first);
        for (uint32_t t = 90000; t < 90500; t += 10) pw_step(&p, t, 9000, zero, 1);
        for (first = 0; first < 90000 && !pw_step(&p, 90500 + first, 24000, zero, 1); ) first += 10;
        OK(first == 1000 + b * 16000u, "board %d is back %u ms after a dip", b + 1, first);
    }
}

static void t_wrap(void)                              /* nothing to do for a long time: the clock wraps at 24.9 and 49.7 days */
{
    uint32_t start[] = {0, 0x7FFF0000u, 0xFFFFF000u}; int days[] = {10, 26, 30, 48, 60};
    for (int k = 0; k < 3; k++) for (int d = 0; d < 5; d++) {
        pw_init(&p, start[k], 0, 0);
        uint32_t t = start[k];
        for (uint32_t i = 0; i < days[d] * 86400u; i++) { t += 1000; pw_step(&p, t, 24000, zero, 1); }
        cmd(t, OP_ON, 1, 0); pw_step(&p, t, 24000, zero, 1); t += 100;
        OK(pw_step(&p, t, 24000, zero, 1) == 1, "blocked after %d days, start %d", days[d], k);
    }
}

static void t_memory(void)
{
    uint8_t ee[REC_N * REC_LEN], r[REC_LEN]; memset(ee, 0xFF, sizeof ee); OK(rec_newest(ee) < 0, "blank");
    memset(ee, 0, sizeof ee); OK(rec_newest(ee) < 0, "zeros"); memset(ee, 0xFF, sizeof ee);
    int slot = 0; uint8_t seq = 0; uint16_t prev = 0; srand(1);
    for (int i = 0; i < 2000; i++) {
        uint16_t w = (uint16_t)rand(); slot = (slot + 1) % REC_N; rec_make(r, ++seq, w, set_default);
        int cut = rand() % 9;                          /* power lost after `cut` bytes, the rest erased */
        uint8_t save[sizeof ee]; memcpy(save, ee, sizeof ee);
        for (int j = 0; j < REC_LEN; j++) ee[slot * REC_LEN + j] = j < cut ? r[j] : 0xFF;
        int8_t n = rec_newest(ee);
        if (i > 0) { uint16_t g = n < 0 ? 0 : (uint16_t)(ee[n * 8 + 1] | ee[n * 8 + 2] << 8); OK(g == prev || g == w, "record %d lost", i); }
        memcpy(ee, save, sizeof ee); memcpy(ee + slot * REC_LEN, r, REC_LEN);
        n = rec_newest(ee); OK(n == slot, "newest %d is %d", slot, n); prev = w;
    }
    uint8_t s[4] = {10, RESTORE_LAST, 5, 140};
    rec_make(r, 1, 0x1234, s); pw_init(&p, 0, 0, r); OK(p.wanted == 0x1234 && p.on == 0, "last");
    s[1] = RESTORE_OFF; rec_make(r, 1, 0x1234, s); pw_init(&p, 0, 0, r); OK(p.wanted == 0, "stay off");
    s[1] = RESTORE_ALL; rec_make(r, 1, 0x1234, s); pw_init(&p, 0, 0, r); OK(p.wanted == 0xFFFF, "all on");
}

static double measure(double amps, int shape, double hz, double off, double noise, double *truth)   /* as the timer does it */
{
    int32_t sum = 0; uint32_t sq = 0; double vdd = 3280, t2 = 0; int n = 333;
    for (int i = 0; i < n; i++) {
        double x = 0;
        for (int c = 0; c < 4; c++) {
            double t = i * 600e-6 + c * 12e-6, ph = fmod(t * hz, 1.0), a = sin(2 * M_PI * ph);
            double v = shape == 0 ? a * sqrt(2) : (fabs(a) > .85 ? (a > 0 ? 1 : -1) * (fabs(a) - .85) * 21 : 0);   /* 1: short peaks, as a simple power supply */
            v *= amps; if (!c) t2 += v * v;
            x += floor((vdd / 2 + off + v / 20 * 1000) / vdd * 1023 + noise * ((double)rand() / RAND_MAX - .5) + .5);
        }
        int d = (int)x - ADC_MID; sum += d; sq += (uint32_t)(d * d);
    }
    *truth = sqrt(t2 / n) * 1000;
    return rms_ma(sum, sq, 333, 3280);
}
static void t_rms(void)
{
    double e; srand(2);
    for (uint32_t v = 0; v < 200000; v++) { uint32_t r = isqrt32(v * 21001u); OK(r * r <= v * 21001u && (uint64_t)(r + 1) * (r + 1) > v * 21001u, "sqrt"); }
    double A[] = {0, .1, .3, 1.3, 5, 10.4, 16};
    for (int s = 0; s < 2; s++) for (int i = 0; i < 7; i++) for (int h = 50; h <= 60; h += 10) for (int o = -30; o <= 30; o += 30) {
        if (s && A[i] > 5.1) continue;
        double g = measure(A[i], s, h + .03, o, 1.0, &e), tol = 30 + e * .01;
        OK(fabs(g - e) < tol, "%s %.1f A %d Hz offset %d mV: %.0f mA for %.0f", s ? "peaks" : "sine", A[i], h, o, g, e);
        if (h == 50 && !o) printf("  %-5s %5.0f mA is read as %5.0f mA\n", s ? "peaks" : "sine", e, g);
    }
    OK(rms_ma(0, 333u * 2046u * 2046u, 333, 3280) > 32000, "full scale %u", rms_ma(0, 333u * 2046u * 2046u, 333, 3280));
    OK(rms_ma(333 * 2046, 333u * 2046u * 2046u, 333, 3280) == 0, "constant"); OK(abs(vdd_mv(3119) - 3280) < 3, "vdd"); OK(abs(v24_mv(1343, 3280) - 23980) < 60, "24 V: %u", v24_mv(1343, 3280));
}

/* 1000 h of random use: what must never happen */
static void t_random(void)
{
    srand(3); pw_init(&p, 0, 0, 0);
    uint16_t on = 0, m[2] = {0, 0}, v24 = 24000; uint32_t t = 0, last = 0; int had = 0;
    for (long i = 0; i < 36000000; i++) {
        t += 100;
        int r = rand() % 20000;
        if (r < 40) cmd(t, (uint8_t)(1 + r % 3), (uint16_t)rand(), (uint8_t)(2 + rand() % 20));
        else if (r == 40) v24 = (uint16_t)(rand() % 26000); else if (r < 60) v24 = 24000;
        m[0] = (uint16_t)(bits(p.on & 255) * 2000); m[1] = (uint16_t)(bits(p.on >> 8) * 1300);   /* A would go over the limit */
        uint16_t v = pw_step(&p, t, v24, m, 1), up = v & (uint16_t)~on;
        if (bits(up) > 1 || (v & ~p.wanted) || (v & p.cyc) || (up && had && t - last < 1000) || (up && v24 < 20000) || (v && v24 < 14000) || bits(v & 255) > 7) { OK(0, "rule broken at %u: %04x to %04x", t, on, v); return; }
        if (up) { last = t; had = 1; }
        on = v;
    }
    OK(1, "random");
}

int main(void)
{
    t_check(); t_i2c(); t_chain(); t_sequence(); t_wrap(); t_memory(); t_rms(); t_random();
    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
