/*
 * The USB hub's configuration EEPROM (U44, 24C02 on PC2/PC3) of Console Server 48 and 32, and the SELECT frames.
 * No register access in here, so test/test_hub.c can run it on a PC (`make test`); the same code writes
 * the image files in ../hub-eeprom (`make hub-files`).
 *
 * Register map: Microchip USB2517 datasheet DS00001598C, section 7.2.1. The hub reads the EEPROM once
 * after each reset. It is written with RESET_N low.
 */
#ifndef HUB_H
#define HUB_H
#include <stdint.h>

#define HUB_MFR      "TKOC Computer And Design"   /* the udev rules match these two */
#define HUB_PRODUCT  "Console Server 48"
#define HUB_PRODUCT_32 "Console Server 32"        /* as long as the other one */
#define HUB_USED     0x7E                         /* ports with a chip: 1-6 */
#define HUB_USED_32  0x4E                         /* 1, 2, 3 and 6: port 4 has nothing connected, 5 is socket J27 */
#define HUB_SWAP     0xFE                         /* ports with D+ and D- swapped on the board: 1-7 (7 = socket J26) */
#define HUB_SWAP_32  0xDE                         /* J27's pair on port 5 is not swapped */
#define HUB_SERIAL   "HUB1"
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

static uint8_t model = 48;                        /* or 32, set at the start by main.c */

static const uint8_t hub_head[0x16] = {
    0x24, 0x04,                                   /* 00 vendor 0424 */
    0x17, 0x25,                                   /* 02 product 2517 */
    0x00, 0x00,                                   /* 04 device 0000 */
    0x9B,  /* 06 self-powered, one TT per port, individual over-current sensing (OCSx_N have pull-ups: never trips) */
    0x28,  /* 07 no dynamic power switching, 8 ms over-current timer, compound device */
    0x01,  /* 08 strings on, standard port numbering */
    HUB_USED,  /* 09 ports with a chip are non-removable, the sockets are not (hub_byte() has the 32-port value) */
    0x00, 0x00,                                   /* 0A all ports on. Port 4 of the 32-port board is on and empty: the hub can
                                                   * renumber the ports behind a disabled one, and the Pi's rules use the numbers */
    0x01, 0x32, 0x01, 0x32,                       /* 0C 2 mA from VBUS self-powered, 100 mA bus-powered */
    0x32,                                         /* 10 power-on time 100 ms */
    0x04, 0x09,                                   /* 11 language 0409 */
    sizeof(HUB_MFR) - 1, sizeof(HUB_PRODUCT) - 1, sizeof(HUB_SERIAL) - 1
};

static uint8_t hub_char(const char *s, uint8_t len, uint8_t off)     /* UTF-16LE */
{
    return (off & 1) || off / 2 >= len ? 0 : (uint8_t)s[off / 2];
}
/* byte a of the image */
static uint8_t hub_byte(uint8_t a)
{
    if (a == 0x09 && model == 32) return HUB_USED_32;
    if (a < 0x16) return hub_head[a];
    if (a < 0x54) return hub_char(HUB_MFR, sizeof(HUB_MFR) - 1, (uint8_t)(a - 0x16));
    if (a < 0x92) return hub_char(model == 32 ? HUB_PRODUCT_32 : HUB_PRODUCT, sizeof(HUB_PRODUCT) - 1, (uint8_t)(a - 0x54));
    if (a < 0xD0) return hub_char(HUB_SERIAL, sizeof(HUB_SERIAL) - 1, (uint8_t)(a - 0x92));
    if (a == 0xFA) return model == 32 ? HUB_SWAP_32 : HUB_SWAP;          /* PRTSP */
    return 0;
}

/* compare the EEPROM with the image. Only reads. */
static uint8_t hub_classify(void)
{
    uint8_t same = 1, blank = 1, ours = 1, a = 0;
    i2c_start();
    if (!i2c_write(EE_ADDR) || !i2c_write(0)) { i2c_stop(); return EE_NO_ANSWER; }
    i2c_start();
    if (!i2c_write(EE_ADDR | 1)) { i2c_stop(); return EE_NO_ANSWER; }
    do {
        uint8_t b = i2c_read(a != 0xFF), want = hub_byte(a);
        if (b != want) {
            same = 0;
            if (a >= HUB_ID_PAGE && a < HUB_ID_PAGE + EE_PAGE) ours = 0;
        }
        if (b != 0xFF) blank = 0;
    } while (a++ != 0xFF);
    i2c_stop();
    return same ? EE_SAME : blank ? EE_BLANK : ours ? EE_OLD : EE_FOREIGN;
}

static uint8_t hub_write_page(uint8_t a)
{
    i2c_start();
    uint8_t ok = i2c_write(EE_ADDR) && i2c_write(a);
    for (uint8_t i = 0; ok && i < EE_PAGE; i++) ok = i2c_write(hub_byte((uint8_t)(a + i)));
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
static uint8_t hub_write(void)
{
    if (!hub_write_page(HUB_ID_PAGE)) return 0;
    for (uint8_t p = 0; p < 256 / EE_PAGE; p++)
        if (p != HUB_ID_PAGE / EE_PAGE && !hub_write_page((uint8_t)(p * EE_PAGE))) return 0;
    return hub_classify() == EE_SAME;
}

/* ---- board: both ID pins high. Rev B, C1 and D always pull at least one low.
 * Console Server 32 has the two pins joined, on the 48 each has its own pull-up: so when one is pulled low,
 * the other follows only on the 32. id0 = level of ID0 while ID1 is held low ---- */
#define MODEL_STRAPS 3
static inline uint8_t model_ok(uint8_t straps) { return straps == MODEL_STRAPS; }
static inline uint8_t model_of(uint8_t id0) { return id0 ? 48 : 32; }

/* ---- SELECT frame: a command for the chip with this serial number (the same frame as on Rev B-D) ---- */
#define UID_LEN 10
#define SEL_LEN (UID_LEN + 3)                     /* serial number, action, value, inverted value */
enum { SEL_BLINK = 2, SEL_QUIET = 3,
       SEL_SERIAL = 0x80 };                       /* + high byte of the serial number; value = low byte (fw 0x07) */
/* the action if the frame is whole, valid and meant for this chip, otherwise 0 */
static uint8_t sel_action(const uint8_t *f, const uint8_t *uid)
{
    for (uint8_t i = 0; i < UID_LEN; i++) if (f[i] != uid[i]) return 0;
    uint8_t act = f[UID_LEN], v = f[UID_LEN + 1];
    if (act & SEL_SERIAL)                         /* can't be undone, so the check byte covers the action too */
        return (uint8_t)~(v ^ act) == f[UID_LEN + 2] ? SEL_SERIAL : 0;
    if ((uint8_t)~v != f[UID_LEN + 2] || act < SEL_BLINK || act > SEL_QUIET) return 0;
    return act;
}
#endif
