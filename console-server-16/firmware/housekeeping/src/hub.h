/*
 * The USB hub's configuration EEPROM (U20, 24LC02B on PC2/PC3) and the board number.
 * No register access in here, so test/test_hub.c can run it on a PC (`make test`); the same code writes
 * the image files in ../hub-eeprom (`make hub-files`).
 *
 * Register map: Microchip USB251xB/xBi datasheet DS00001692C, section 5.1. The hub reads the EEPROM once
 * after each reset. With RESET_N low it releases the bus (section 5.2.4), and that is when we write.
 */
#ifndef HUB_H
#define HUB_H
#include <stdint.h>

#define HUB_MFR      "TKOC Computer And Design"   /* 99-console-server.rules matches these three */
#define HUB_PRODUCT  "USB Console Server"
#define HUB_SERIAL   "HUB"                        /* + board number */
#define HUB_ID_PAGE  0x18                         /* "KOC " of the manufacturer: written first, so an
                                                   * interrupted write is still recognised as ours */
#define EE_ADDR      0xA0
#define EE_PAGE      8

/* supplied by main.c (bit-banged bus) or by the test (simulated EEPROM) */
static void i2c_start(void);
static void i2c_stop(void);
static uint8_t i2c_write(uint8_t b);              /* 1 = ACK */
static uint8_t i2c_read(uint8_t ack);
static void hub_wait_ms(void);                    /* 1 ms, feeds the watchdog */

enum { HUB_UNKNOWN, HUB_OK, HUB_FOREIGN, HUB_ERROR };                /* HUB_CFG register */
enum { EE_SAME, EE_BLANK, EE_OLD, EE_FOREIGN, EE_NO_ANSWER };        /* hub_classify() */

static const uint8_t hub_head[0x16] = {
    0x24, 0x04,                                   /* 00 vendor 0424 */
    0x14, 0x25,                                   /* 02 product 2514 */
    0xB3, 0x0B,                                   /* 04 device 0BB3 */
    0x9B,  /* 06 self-powered, one TT per port, individual over-current sensing (OCS_N is pulled up: never trips) */
    0x28,  /* 07 no dynamic power switching, 8 ms over-current timer, compound device */
    0x01,  /* 08 strings on, standard port numbering */
    0x1E,  /* 09 ports 1-4 are non-removable */
    0x00, 0x00,                                   /* 0A no port disabled */
    0x01, 0x32, 0x01, 0x32,                       /* 0C 2 mA from VBUS self-powered, 100 mA bus-powered */
    0x32,                                         /* 10 power-on time 100 ms */
    0x04, 0x09,                                   /* 11 language 0409 */
    sizeof(HUB_MFR) - 1, sizeof(HUB_PRODUCT) - 1, sizeof(HUB_SERIAL)
};

static uint8_t hub_char(const char *s, uint8_t len, uint8_t off)     /* UTF-16LE */
{
    return (off & 1) || off / 2 >= len ? 0 : (uint8_t)s[off / 2];
}
/* byte a of the image for a board (0 = board 1) */
static uint8_t hub_byte(uint8_t a, uint8_t board)
{
    if (a < 0x16) return hub_head[a];
    if (a < 0x54) return hub_char(HUB_MFR, sizeof(HUB_MFR) - 1, (uint8_t)(a - 0x16));
    if (a < 0x92) return hub_char(HUB_PRODUCT, sizeof(HUB_PRODUCT) - 1, (uint8_t)(a - 0x54));
    if (a == 0x92 + 2 * (sizeof(HUB_SERIAL) - 1)) return (uint8_t)('1' + board);
    if (a < 0xD0) return hub_char(HUB_SERIAL, sizeof(HUB_SERIAL) - 1, (uint8_t)(a - 0x92));
    if (a == 0xFA) return 0x1E;                   /* PRTSP: D+/D- of ports 1-4 are swapped on the board */
    return 0;
}

/* compare the EEPROM with the image. Only reads. */
static uint8_t hub_classify(uint8_t board)
{
    uint8_t same = 1, blank = 1, ours = 1, a = 0;
    i2c_start();
    if (!i2c_write(EE_ADDR) || !i2c_write(0)) { i2c_stop(); return EE_NO_ANSWER; }
    i2c_start();
    if (!i2c_write(EE_ADDR | 1)) { i2c_stop(); return EE_NO_ANSWER; }
    do {
        uint8_t b = i2c_read(a != 0xFF), want = hub_byte(a, board);
        if (b != want) {
            same = 0;
            if (a >= HUB_ID_PAGE && a < HUB_ID_PAGE + EE_PAGE) ours = 0;
        }
        if (b != 0xFF) blank = 0;
    } while (a++ != 0xFF);
    i2c_stop();
    return same ? EE_SAME : blank ? EE_BLANK : ours ? EE_OLD : EE_FOREIGN;
}

static uint8_t hub_write_page(uint8_t a, uint8_t board)
{
    i2c_start();
    uint8_t ok = i2c_write(EE_ADDR) && i2c_write(a);
    for (uint8_t i = 0; ok && i < EE_PAGE; i++) ok = i2c_write(hub_byte((uint8_t)(a + i), board));
    i2c_stop();
    if (!ok) return 0;
    for (uint8_t t = 0; t < 20; t++) {            /* it does not answer while it stores the page (5 ms) */
        hub_wait_ms();
        i2c_start();
        ok = i2c_write(EE_ADDR);
        i2c_stop();
        if (ok) return 1;
    }
    return 0;
}
/* Write the whole image and read it back. The hub must be held in reset. */
static uint8_t hub_write(uint8_t board)
{
    if (!hub_write_page(HUB_ID_PAGE, board)) return 0;
    for (uint8_t p = 0; p < 256 / EE_PAGE; p++)
        if (p != HUB_ID_PAGE / EE_PAGE && !hub_write_page((uint8_t)(p * EE_PAGE), board)) return 0;
    return hub_classify(board) == EE_SAME;
}

/* ---- board number: USERROW byte 2 (1..3) when set, otherwise the ID straps ---- */
#define UR_BOARD 2
static inline uint8_t board_index(uint8_t userrow2, uint8_t straps)
{
    return userrow2 >= 1 && userrow2 <= 3 ? (uint8_t)(userrow2 - 1) : straps;
}

/* ---- SELECT frame: a command for the one chip with this serial number, so it also works while two
 *      boards share an address ---- */
#define UID_LEN 10
#define SEL_LEN (UID_LEN + 3)                     /* serial number, action, value, inverted value */
enum { SEL_BOARD = 1, SEL_BLINK = 2, SEL_QUIET = 3,
       SEL_SERIAL = 0x80 };                       /* + high byte of the serial number; value = low byte (fw 0x07) */
/* the action if the frame is whole, valid and meant for this chip, otherwise 0 */
static uint8_t sel_action(const uint8_t *f, const uint8_t *uid)
{
    for (uint8_t i = 0; i < UID_LEN; i++) if (f[i] != uid[i]) return 0;
    uint8_t act = f[UID_LEN], v = f[UID_LEN + 1];
    if (act & SEL_SERIAL)                         /* can't be undone, so the check byte covers the action too */
        return (uint8_t)~(v ^ act) == f[UID_LEN + 2] ? SEL_SERIAL : 0;
    if ((uint8_t)~v != f[UID_LEN + 2] || act < SEL_BOARD || act > SEL_QUIET) return 0;
    if (act == SEL_BOARD && v > 3) return 0;      /* 0 = back to the straps */
    return act;
}
#endif
