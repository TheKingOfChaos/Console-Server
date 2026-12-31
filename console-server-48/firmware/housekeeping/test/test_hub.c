/* PC test of src/hub.h and src/serial.h against a simulated 24C02: `make test`. With "write" it makes the image files. */
#include <stdio.h>
#include <string.h>
#include "../src/hub.h"
#include "../src/serial.h"
#define HUB_FILE (model == 32 ? "hub-32.bin" : "hub.bin")

static int bad, n;
static void check(const char *what, unsigned got, unsigned want)
{
    n++;
    if (got != want) { bad++; printf("FAIL %s: got %u, want %u\n", what, got, want); }
}

/* ---- 24C02: 8-byte pages that wrap, busy for 5 ms after a write, stored on STOP ---- */
static uint8_t mem[256], page[8], loaded, ptr, base;
static int state, busy, absent, die_after = -1, pages;    /* state: 0 idle, 1 control, 2 address, 3 data, 4 read */
static void i2c_start(void) { state = 1; loaded = 0; }
static void i2c_stop(void)
{
    if (state == 3 && loaded && die_after != 0) {
        for (int i = 0; i < 8; i++) if (loaded >> i & 1) mem[base + i] = page[i];
        busy = 5; pages++;
        if (die_after > 0) die_after--;
    }
    state = 0;
}
static uint8_t i2c_write(uint8_t b)
{
    if (absent || die_after == 0) return 0;
    if (state == 1) {
        if ((b & 0xFE) != EE_ADDR || busy) { state = 0; return 0; }
        state = (b & 1) ? 4 : 2;
        return 1;
    }
    if (state == 2) { ptr = b; base = b & 0xF8; state = 3; return 1; }
    if (state == 3) { page[ptr & 7] = b; loaded |= (uint8_t)(1 << (ptr & 7)); ptr = (uint8_t)(base | ((ptr + 1) & 7)); return 1; }
    return 0;
}
static uint8_t i2c_read(uint8_t ack)
{
    uint8_t b = state == 4 ? mem[ptr++] : 0xFF;
    if (!ack) state = 0;
    return b;
}
static void hub_wait_ms(void) { if (busy) busy--; }

static int run(int argc, char **argv)              /* once for each board */
{
    char w[300];
    memset(mem, 0, 256); state = busy = absent = pages = 0; die_after = -1;
    uint8_t img[256], file[257];
    for (int a = 0; a < 256; a++) img[a] = hub_byte((uint8_t)a);
    snprintf(w, sizeof w, "%s/%s", argv[1], HUB_FILE);
    if (argc > 2) {
        FILE *f = fopen(w, "wb");
        if (!f || fwrite(img, 1, 256, f) != 256 || fclose(f)) { perror(w); return 1; }
        return 0;
    }
    FILE *fl = fopen(w, "rb");
    size_t len = fl ? fread(file, 1, sizeof file, fl) : 0;
    if (fl) fclose(fl);
    check(w, len == 256 && !memcmp(file, img, 256), 1);
    check("product id", img[2] | img[3] << 8, 0x2517);
    check("swapped ports", img[0xFA], model == 32 ? 0xDE : 0xFE);
    check("ports with a chip non-removable", img[0x09], model == 32 ? 0x4E : 0x7E);
    check("no port disabled", img[0x0A] | img[0x0B], 0);
    check("serial string ends in 1", img[0x92 + 6], '1');
    check("both names as long", sizeof(HUB_PRODUCT), sizeof(HUB_PRODUCT_32));
    check("board in the name", img[0x54 + 30], model == 32 ? '3' : '4');
    check("string lengths", img[0x13] == strlen(HUB_MFR) && img[0x14] == strlen(HUB_PRODUCT) && img[0x15] == 4, 1);
    memset(mem, 0xFF, 256);
    check("blank", hub_classify(), EE_BLANK);
    check("write", hub_write(), 1);
    check("32 page writes", (unsigned)pages, 32);
    check("contents", !memcmp(mem, img, 256), 1);
    check("same", hub_classify(), EE_SAME);
    mem[0xFA] = 0;
    check("a changed setting is repaired", hub_classify(), EE_OLD);

    /* power lost after any number of pages: always recognised, so the next start finishes the job */
    for (int k = 0; k < 32; k++) {
        memset(mem, 0xFF, 256);
        busy = 0; die_after = k;
        check("cut write fails", hub_write(), 0);
        die_after = -1; busy = 0;
        check("cut write state", hub_classify(), k ? EE_OLD : EE_BLANK);
        check("finished later", hub_write(), 1);
    }
    memset(mem, 0, 256);
    check("all zero is not blank", hub_classify(), EE_FOREIGN);
    memcpy(mem, "\x24\x04\x14\x25\xB3\x0B\x9B", 7);
    check("someone else's image", hub_classify(), EE_FOREIGN);
    absent = 1;
    check("no EEPROM", hub_classify(), EE_NO_ANSWER);
    check("no EEPROM, write", hub_write(), 0);

    /* model straps */
    for (uint8_t k = 0; k < 4; k++) check("model", model_ok(k), k == 3);
    check("ID0 stays high: 48", model_of(0x10), 48);
    check("ID0 follows: 32", model_of(0), 32);

    /* SELECT frames */
    uint8_t uid[UID_LEN] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10}, f[SEL_LEN];
    memcpy(f, uid, UID_LEN);
    f[10] = SEL_BLINK; f[11] = 2; f[12] = (uint8_t)~2;
    check("for us", sel_action(f, uid), SEL_BLINK);
    for (int i = 0; i < SEL_LEN; i++) {
        f[i] ^= 0x40;
        check("one wrong byte", sel_action(f, uid), 0);
        f[i] ^= 0x40;
    }
    f[10] = 1;
    check("set board number is refused", sel_action(f, uid), 0);

    /* serial number: every number survives storing, and a stored one can't be replaced */
    uint8_t blank[SERIAL_LEN] = {0xFF, 0xFF, 0xFF, 0xFF}, a[SERIAL_LEN], c[SERIAL_LEN];
    check("blank serial", serial_get(blank), 0);
    int wrong = 0;
    for (unsigned k = 1; k <= SERIAL_MAX; k++) {
        f[10] = (uint8_t)(SEL_SERIAL | k >> 8); f[11] = (uint8_t)k; f[12] = (uint8_t)~(f[10] ^ f[11]);
        if (sel_action(f, uid) != SEL_SERIAL) wrong++;
        if (!serial_make(blank, 'A', 0, (uint16_t)k, a) || serial_get(a) != k || a[0] != 'A') wrong++;
        if (serial_make(a, 'A', 0, (uint16_t)(k % SERIAL_MAX + 1), c) || serial_make(a, 'A', 0, (uint16_t)k, c)) wrong++;
    }
    check("all serial numbers", (unsigned)wrong, 0);
    for (int i = 0; i < SEL_LEN; i++) for (int bit = 0; bit < 8; bit++) {
        f[i] ^= (uint8_t)(1 << bit);
        check("serial frame, one wrong bit", sel_action(f, uid), 0);
        f[i] ^= (uint8_t)(1 << bit);
    }
    for (int i = 0; i < SERIAL_LEN; i++) for (int bit = 0; bit < 8; bit++) {
        memcpy(c, a, SERIAL_LEN);
        c[i] ^= (uint8_t)(1 << bit);
        check("damaged serial is none", serial_get(c), 0);
    }
    check("serial 0", serial_make(blank, 'A', 0, 0, c), 0);
    check("serial 10000", serial_make(blank, 'A', 0, 10000, c), 0);
    check("unknown revision", serial_make(blank, 0, 0, 1, c), 0);
    check("mark does not match", serial_make(blank, 'A', 1, 1, c), 0);
    printf("%d checks, %d failed\n", n, bad);
    return bad != 0;
}

int main(int argc, char **argv)
{
    if (argc < 2) return 2;
    model = 48;
    int r = run(argc, argv);
    model = 32;
    return run(argc, argv) | r;
}
