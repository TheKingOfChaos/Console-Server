/* PC test of src/feeds.h: `make test` */
#include <stdio.h>
#include <stdlib.h>
#include "../src/feeds.h"

static int bad, n;
static void check(const char *what, unsigned got, unsigned want)
{
    n++;
    if (got != want) { bad++; printf("FAIL %s: got %u, want %u\n", what, got, want); }
}

/* FEED_SENSE in mV; ra/rb/rg are resistor tolerance factors, pull = pull-up conductance (S) to 3.3 V */
static double sense(double a, double b, double ra, double rb, double rg, double pull)
{
    double ga = 1 / (100e3 * ra), gb = 1 / (47e3 * rb), gg = 1 / (2.2e3 * rg);
    return (a * ga + b * gb + 3300 * pull) / (ga + gb + gg + pull);
}
static uint8_t decode(double a, double b, double ra, double rb, double rg, double drop)
{
    double hi = a > b ? a : b;
    return feeds_decode((uint16_t)sense(a, b, ra, rb, rg, 0), (uint16_t)(hi - drop));
}

int main(void)
{
    static const double tol[] = {0.98, 1.0, 1.02};
    char w[96];
    /* every state, 18..30 V, 2 % resistors, 0.3..1.2 V drop, 0..0.5 V left on a dead feed */
    for (int v = 18000; v <= 30000; v += 500)
        for (int i = 0; i < 27; i++)
            for (double drop = 300; drop <= 1200; drop += 300)
                for (double dead = 0; dead <= 500; dead += 250) {
                    double x = tol[i % 3], y = tol[i / 3 % 3], z = tol[i / 9];
                    snprintf(w, sizeof w, "%d mV tol %d drop %.0f dead %.0f", v, i, drop, dead);
                    check(w, decode(v, dead, x, y, z, drop), FEED_A);
                    check(w, decode(dead, v, x, y, z, drop), FEED_B);
                    check(w, decode(v, v, x, y, z, drop), FEED_A | FEED_B);
                    /* fed over the chain, nothing on this board's J10 */
                    check(w, feeds_decode((uint16_t)sense(dead, dead, x, y, z, 0), (uint16_t)(v - drop)), 0);
                }
    /* two supplies set 10 % apart, either way round */
    check("A 10 % low", decode(21600, 24000, 1, 1, 1, 600), 3);
    check("B 10 % low", decode(24000, 21600, 1, 1, 1, 600), 3);

    /* revision: PA7 at start-up with the 20..50k pull-up on, all feeds on at 30 V */
    for (double r = 20e3; r <= 50e3; r += 10e3) {
        double mv = sense(30000, 30000, 1.02, 1.02, 1.02, 1 / r);
        check("Rev D loads PA7", mv * 16368 / 2500 < PA7_OPEN_SUM, 1);
    }
    /* the ID resistor: 20..50k pull-up, 5 % resistors, any mix of feeds on Rev D, any float on an open pin */
    #define SUM(mv) ((uint16_t)((mv) >= 2500 ? 16368 : (mv) * 16368 / 2500))
    for (double r = 20e3; r <= 50e3; r += 5e3)
        for (double t = 0.95; t < 1.06; t += 0.05) {
            double rid = 22e3 * t;
            check("Rev C1", pa7_decode(SUM(3300 * rid / (rid + r)), 0), PA7_ID_C1);
            for (int a = 0; a <= 30000; a += 3000)
                for (int b = 0; b <= 30000; b += 3000) {
                    double on = sense(a, b, 1, 1, t, 1 / r), off = sense(a, b, 1, 1, t, 0);
                    check("Rev D", pa7_decode(SUM(on), SUM(off)), PA7_FEEDS);
                    check("Rev D, feeds rising", pa7_decode(SUM(sense(a / 2, b / 2, 1, 1, t, 1 / r)), SUM(off)), PA7_FEEDS);
                }
        }
    for (unsigned off = 0; off <= 16368; off += 16) check("open", pa7_decode(16368, (uint16_t)off), PA7_OPEN);
    /* mark (0 = blank USERROW), options, PA7 -> revision, U35 expected, feed monitor, wrong mark */
    static const struct { uint8_t mark, opt, pa7, rev, u35, feeds, wrong; } m[] = {
        {0, 0xFF, PA7_OPEN, 'B', 0, 0, 0}, {0, 0xFF, PA7_ID_C1, 'C', 1, 0, 0}, {0, 0xFF, PA7_FEEDS, 'D', 1, 1, 0},
        {'B', 0, PA7_OPEN, 'B', 0, 0, 0},  {'B', 0, PA7_ID_C1, 'B', 0, 0, 1},  {'B', 0, PA7_FEEDS, 'B', 0, 0, 1},
        {'C', 1, PA7_OPEN, 'C', 1, 0, 1},  {'C', 1, PA7_ID_C1, 'C', 1, 0, 0},  {'C', 1, PA7_FEEDS, 'C', 1, 0, 1},
        {'D', 3, PA7_OPEN, 'D', 1, 1, 1},  {'D', 3, PA7_ID_C1, 'D', 1, 1, 1},  {'D', 3, PA7_FEEDS, 'D', 1, 1, 0}};
    for (unsigned i = 0; i < sizeof m / sizeof *m; i++) {
        snprintf(w, sizeof w, "board table row %u", i);
        check(w, board_rev(m[i].mark, m[i].pa7), m[i].rev);
        check(w, u35_expected(m[i].mark, m[i].opt, m[i].pa7), m[i].u35);
        check(w, feeds_fitted(m[i].mark, m[i].opt, m[i].pa7), m[i].feeds);
        check(w, mark_wrong(m[i].mark, m[i].pa7), m[i].wrong);
    }

    /* debounce: a short dip is ignored, a real loss is reported and clears when the feed returns */
    struct feeds f = {0, 0, 0, 0};
    for (int i = 0; i < 4; i++) feeds_update(&f, 3);
    check("not live yet", f.live, 0);
    feeds_update(&f, 3);
    check("both live", f.live, 3);
    for (int i = 0; i < 4; i++) feeds_update(&f, 1);
    feeds_update(&f, 3);
    check("dip ignored", feeds_lost(&f), 0);
    for (int i = 0; i < 5; i++) feeds_update(&f, 1);
    check("B lost", feeds_lost(&f), FEED_B);
    for (int i = 0; i < 5; i++) feeds_update(&f, 3);
    check("B back", feeds_lost(&f), 0);
    struct feeds one = {0, 0, 0, 0};
    for (int i = 0; i < 9; i++) feeds_update(&one, 1);
    check("single supply is no fault", feeds_lost(&one), 0);

    printf("%d checks, %d failed\n", n, bad);
    return bad != 0;
}
