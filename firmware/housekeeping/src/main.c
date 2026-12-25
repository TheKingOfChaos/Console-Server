/*
 * Housekeeping MCU firmware: ATtiny3216 (U6) on the USB console server board, Rev B, C, C1 and D.
 *
 * - I2C target to the Raspberry Pi on PB1/PB0 (TWI0) at 0x30 + board index (board 1 = 0x30,
 *   board 2 = 0x31, board 3 = 0x32), from the USERROW when set, otherwise from the ID straps. 100 kHz. Every read is served from a
 *   pre-computed register snapshot, so the Pi's BSC (which mishandles clock stretching) never
 *   waits on a calculation.
 * - Rail monitoring: +24V on PA4 (ADC, 2.5 V reference, 47k/4.3k divider); +5V and +3.3V voltage
 *   and current from the two INA219s (U23 at 0x40 on +5V with 5 mOhm, U24 at 0x41 on +3.3V with
 *   10 mOhm) on a bit-banged I2C bus PA5 (SDA) / PA6 (SCL) with its own 4.7k pull-ups.
 * - Rev C: 24 V input voltage, current and power from U35 at 0x42 on the same bus (INA237, or the
 *   pin-compatible INA228, told apart by DEVICE_ID) behind the 10 mOhm input shunt R68.
 * - Board identity in the USERROW (0x1300, kept by a chip erase, so reflashing does not lose it;
 *   written over UPDI with `make rev-b` / `rev-c` / `rev-d`):
 *     byte 0: hardware revision letter 'A'..'Z', served in HW_REV (0x19); anything else reads 0.
 *     byte 1: fitted options, bit 0 = U35 fitted. Cleared on Rev B: U35 is then never probed,
 *             STATUS2 stays clear and the 24 V input registers read 0.
 *             bit 1 = dual 24 V feed fitted (Rev D).
 *     byte 2: board number 1..3, set from the Pi (`hk-status set-board`); anything else: ID straps.
 *     bytes 3..6: serial number, set once from the Pi (`hk-status set-serial`), see serial.h.
 *   A board without a mark is recognised by its hardware: the resistor from PA7 to GND (none Rev B,
 *   22k Rev C1, 2.2k Rev D, see feeds.h). HW_INFO (0x21) says whether the letter was marked
 *   or detected, whether mark and hardware disagree, and whether this is a Rev C1.
 * - Rev D: which of the two 24 V feeds are alive, from FEED_SENSE on PA7 (feeds.h). A feed that was
 *   alive and is gone sets FEED_LOST in STATUS2 until it returns or CMD_CLEAR_ALERT.
 * - ALERT (PA2) is open-drain: pulled low while a masked status bit is latched.
 * - RESET_REQ (PA3) from the Pi, active high: a rising edge resets the USB hub and the four FT4232H.
 *   HUB_MR_N (PC0) and FTDI_RST_N (PC1) are open-drain (pulled up on the rails they reset).
 * - PC2/PC3 are the hub's EEPROM bus (hub.h). One second after the hub's rail comes up the EEPROM is read;
 *   a blank one, or our own for another board number, is written with the hub held in reset. An EEPROM
 *   with other contents is left alone (CMD_WRITE_HUB overwrites it). The pins are open-drain and only
 *   used while the rail is up: the MCU outlives +3.3V by design.
 * - Heartbeat on the status LED (PA1); debug UART on J19 (TX PB2, RX PB3, 115200 8N1, open-drain
 *   because the SPARE lines are shared over the board link): a banner at boot, 's' prints status.
 *
 * Clock: internal 20 MHz / 2 = 10 MHz (20 MHz needs 4.5 V; we run at 3.3 V). Factory fuses are fine:
 * do NOT set RSTPINCFG to RESET (PA0 is UPDI; recovering it needs a 12 V pulse).
 */
#define F_CPU 10000000UL
#include <avr/io.h>
#include <avr/interrupt.h>
#include <util/delay.h>
#include <stdint.h>
#include <string.h>
#include "feeds.h"
#include "hub.h"
#include "serial.h"

#define FW_VERSION      0x07
#define WHO_AM_I        0xC5

/* ---- register map (16-bit values little-endian) ---- */
enum {
    REG_WHO_AM_I    = 0x00,  /* 0xC5 */
    REG_FW_VERSION  = 0x01,
    REG_BOARD       = 0x02,  /* bits 1:0 board index (0 = board 1) */
    REG_STATUS      = 0x03,  /* live status bits, see ST_* */
    REG_ALERT_LATCH = 0x04,  /* status bits (masked) latched since the last clear */
    REG_ALERT_MASK  = 0x05,  /* R/W: which status bits drive ALERT; default ST_V24_LOW */
    REG_V24_MV      = 0x06,  /* u16 */
    REG_V5_MV       = 0x08,  /* u16, INA219 U23 bus voltage */
    REG_I5_MA       = 0x0A,  /* s16, U23 shunt current */
    REG_V33_MV      = 0x0C,  /* u16, INA219 U24 bus voltage */
    REG_I33_MA      = 0x0E,  /* s16, U24 shunt current */
    REG_UPTIME_S    = 0x10,  /* u32 */
    REG_RESETS      = 0x14,  /* number of hub/FTDI resets done (wraps) */
    REG_RESET_CAUSE = 0x15,  /* RSTCTRL.RSTFR at power-up */
    REG_STATUS2     = 0x16,  /* live status bits, see ST2_* (fw 0x02) */
    REG_INA24_ID    = 0x17,  /* U35 type: 0x37 INA237, 0x28 INA228, 0 none (fw 0x02) */
    REG_CMD         = 0x18,  /* W: command, see CMD_*; reads back the last command done */
    REG_HW_REV      = 0x19,  /* revision letter: USERROW byte 0, or detected from PA7 (fw 0x05) */
    REG_V24IN_MV    = 0x1A,  /* u16, U35 bus voltage: +24V after the shunt (fw 0x02) */
    REG_I24_MA      = 0x1C,  /* s16, U35 input current, mA (fw 0x02) */
    REG_P24_10MW    = 0x1E,  /* u16, input power in 10 mW steps (fw 0x02) */
    REG_FEEDS       = 0x20,  /* FEED_A/FEED_B live in bits 0/1, seen in bits 4/5, bit 7 = monitor fitted (fw 0x04) */
    REG_HW_INFO     = 0x21,  /* see HWI_* (fw 0x04) */
    REG_FEED_MV     = 0x22,  /* u16, FEED_SENSE voltage at PA7 (fw 0x04) */
    REG_BOARD_SRC   = 0x24,  /* 1 = board number set in the USERROW, 0 = ID straps (fw 0x06) */
    REG_HUB_CFG     = 0x25,  /* hub EEPROM: 0 not checked (hub has no power), 1 good, 2 foreign, 3 error (fw 0x06) */
    REG_UID         = 0x26,  /* 10 bytes, the MCU's serial number (fw 0x06) */
    REG_SERIAL      = 0x30,  /* revision letter in the serial number, 0 = not set; then the number, u16 (fw 0x07) */
    REG_COUNT       = 0x33,
    REG_SELECT      = 0x40   /* W: SEL_LEN bytes, see hub.h (fw 0x06) */
};
enum {
    HWI_MARKED   = 0x01,  /* HW_REV comes from the USERROW, otherwise it was detected */
    HWI_MISMATCH = 0x02,  /* the mark names another revision than the resistor on PA7 */
    HWI_ID_C1    = 0x04   /* Rev C1's ID resistor is fitted: HW_REV 'C' means C1 (fw 0x05) */
};
enum {
    ST_V24_LOW   = 0x01,  /* +24V < 20.0 V */
    ST_V24_HIGH  = 0x02,  /* +24V > 28.0 V */
    ST_V5_BAD    = 0x04,  /* +5V outside 4.75..5.35 V */
    ST_V33_BAD   = 0x08,  /* +3.3V outside 3.14..3.47 V */
    ST_INA5_FAIL = 0x10,  /* U23 does not answer */
    ST_INA33_FAIL= 0x20,  /* U24 does not answer */
    ST_RESET_REQ = 0x40,  /* RESET_REQ line is high */
    ST_ALERT     = 0x80   /* ALERT is being pulled low */
};
enum {
    ST2_INA24_FAIL = 0x01,  /* U35 does not answer, or is not an INA237/INA228 */
    ST2_PWR_IMPLAUSIBLE = 0x02, /* +5V and +3.3V together read more power than comes in: a sensor is off */
    ST2_FEED_LOST = 0x04  /* a 24 V feed that was alive is gone (fw 0x04) */
};
enum {
    CMD_RESET_ALL  = 0x01,  /* hub + FT4232H */
    CMD_RESET_HUB  = 0x02,
    CMD_RESET_FTDI = 0x03,
    CMD_WRITE_HUB  = 0x20,  /* write the hub EEPROM whatever is in it (fw 0x06) */
    CMD_CLEAR_ALERT= 0x10   /* also accepts the loss of a dead 24 V feed */
};

/* ---- double-buffered register snapshot served by the TWI interrupt ---- */
static volatile uint8_t snap[2][REG_COUNT];
static volatile uint8_t snap_active;          /* buffer new transactions read from */
static volatile uint8_t twi_buf;              /* buffer the current transaction latched */
static volatile uint8_t twi_busy;             /* between address match and stop */
static volatile uint8_t twi_ptr, twi_first, twi_sent;
static volatile uint8_t pending_cmd, alert_mask = ST_V24_LOW;
static volatile uint8_t sel[SEL_LEN], sel_ready;
static volatile uint16_t quiet_ms;            /* while > 0 we do not answer to our address (SEL_QUIET) */

/* ---- 1 ms tick ---- */
static volatile uint32_t ms;
ISR(TCB0_INT_vect) { TCB0.INTFLAGS = TCB_CAPT_bm; ms++; if (quiet_ms) quiet_ms--; }
static uint32_t millis(void) { uint32_t t; cli(); t = ms; sei(); return t; }

/* ---------------------------------------------------------------- TWI target (Pi) */
ISR(TWI0_TWIS_vect)
{
    uint8_t s = TWI0.SSTATUS;
    if (s & (TWI_COLL_bm | TWI_BUSERR_bm)) {             /* bus trouble: drop the transaction */
        TWI0.SSTATUS = TWI_COLL_bm | TWI_BUSERR_bm;
        TWI0.SCTRLB = TWI_SCMD_COMPTRANS_gc;
        twi_busy = 0;
        return;
    }
    if (s & TWI_APIF_bm) {
        if ((s & TWI_AP_bm) && quiet_ms) {
            TWI0.SCTRLB = TWI_ACKACT_bm | TWI_SCMD_COMPTRANS_gc;   /* NACK */
        } else if (s & TWI_AP_bm) {                          /* our address (start or repeated start) */
            twi_buf = snap_active;
            twi_busy = 1;
            twi_first = 1;
            twi_sent = 0;
            TWI0.SCTRLB = TWI_SCMD_RESPONSE_gc;             /* ACK */
        } else {                                             /* stop */
            twi_busy = 0;
            TWI0.SCTRLB = TWI_SCMD_COMPTRANS_gc;
        }
        return;
    }
    if (s & TWI_DIF_bm) {
        if (s & TWI_DIR_bm) {                                /* the Pi reads */
            if (twi_sent && (s & TWI_RXACK_bm)) {            /* it NACKed the last byte: done */
                TWI0.SCTRLB = TWI_SCMD_COMPTRANS_gc;
            } else {
                uint8_t p = twi_ptr;
                TWI0.SDATA = (p < REG_COUNT) ? snap[twi_buf][p] : 0xFF;
                twi_ptr = p + 1;
                twi_sent = 1;
                TWI0.SCTRLB = TWI_SCMD_RESPONSE_gc;
            }
        } else {                                             /* the Pi writes */
            uint8_t b = TWI0.SDATA;
            if (twi_first) {
                twi_ptr = b;                                 /* first byte sets the register pointer */
                twi_first = 0;
            } else {
                uint8_t p = twi_ptr;
                if (p == REG_ALERT_MASK) alert_mask = b;
                else if (p == REG_CMD) pending_cmd = b;
                else if (p >= REG_SELECT && p < REG_SELECT + SEL_LEN && !sel_ready) {
                    sel[p - REG_SELECT] = b;
                    if (p == REG_SELECT + SEL_LEN - 1) sel_ready = 1;
                }
                twi_ptr = p + 1;
            }
            TWI0.SCTRLB = TWI_SCMD_RESPONSE_gc;             /* ACK (ACKACT = 0) */
        }
    }
}

static void twi_target_init(uint8_t addr)
{
    TWI0.SADDR = (uint8_t)(addr << 1);
    TWI0.SCTRLA = TWI_DIEN_bm | TWI_APIEN_bm | TWI_PIEN_bm | TWI_ENABLE_bm;
}

/* ---------- bit-banged I2C master: the INA bus (PA5/PA6), or the hub's EEPROM bus (PC2/PC3) */
#define ISDA PIN5_bm
#define ISCL PIN6_bm
#define HSDA PIN2_bm
#define HSCL PIN3_bm
static PORT_t *bus = &PORTA;                                 /* the INA bus, except inside hub_check() */
static uint8_t bsda = ISDA, bscl = ISCL;
static void sda_lo(void) { bus->DIRSET = bsda; }
static void sda_hi(void) { bus->DIRCLR = bsda; }
static void scl_lo(void) { bus->DIRSET = bscl; }
static void scl_hi(void) { bus->DIRCLR = bscl; _delay_us(1); }
static uint8_t sda_in(void) { return (bus->IN & bsda) != 0; }
#define HALF() _delay_us(5)                                  /* ~80 kHz */

static void i2c_start(void) { sda_hi(); scl_hi(); HALF(); sda_lo(); HALF(); scl_lo(); }
static void i2c_stop(void)  { sda_lo(); HALF(); scl_hi(); HALF(); sda_hi(); HALF(); }
static uint8_t i2c_write(uint8_t b)                          /* returns 1 on ACK */
{
    for (uint8_t i = 0; i < 8; i++) {
        if (b & 0x80) sda_hi(); else sda_lo();
        b <<= 1;
        HALF(); scl_hi(); HALF(); scl_lo();
    }
    sda_hi(); HALF(); scl_hi(); HALF();
    uint8_t ack = !sda_in();
    scl_lo();
    return ack;
}
static uint8_t i2c_read(uint8_t ack)
{
    uint8_t b = 0;
    sda_hi();
    for (uint8_t i = 0; i < 8; i++) {
        HALF(); scl_hi(); HALF();
        b = (uint8_t)((b << 1) | sda_in());
        scl_lo();
    }
    if (ack) sda_lo(); else sda_hi();
    HALF(); scl_hi(); HALF(); scl_lo(); sda_hi();
    return b;
}
/* read a 16-bit INA219 register; returns 0 if the chip does not answer */
static uint8_t ina_read(uint8_t addr, uint8_t reg, int16_t *val)
{
    i2c_start();
    if (!i2c_write((uint8_t)(addr << 1)) || !i2c_write(reg)) { i2c_stop(); return 0; }
    i2c_stop();
    i2c_start();
    if (!i2c_write((uint8_t)((addr << 1) | 1))) { i2c_stop(); return 0; }
    uint8_t hi = i2c_read(1), lo = i2c_read(0);
    i2c_stop();
    *val = (int16_t)((hi << 8) | lo);
    return 1;
}

static uint8_t ina_write(uint8_t addr, uint8_t reg, uint16_t val)
{
    i2c_start();
    uint8_t ok = i2c_write((uint8_t)(addr << 1)) && i2c_write(reg) &&
                 i2c_write((uint8_t)(val >> 8)) && i2c_write((uint8_t)val);
    i2c_stop();
    return ok;
}
/* read n (2 or 3) bytes, MSB first, into *val; returns 0 if the chip does not answer */
static uint8_t ina_read_n(uint8_t addr, uint8_t reg, uint8_t n, uint32_t *val)
{
    i2c_start();
    if (!i2c_write((uint8_t)(addr << 1)) || !i2c_write(reg)) { i2c_stop(); return 0; }
    i2c_stop();
    i2c_start();
    if (!i2c_write((uint8_t)((addr << 1) | 1))) { i2c_stop(); return 0; }
    uint32_t v = 0;
    for (uint8_t i = 0; i < n; i++) v = (v << 8) | i2c_read(i + 1 < n);
    i2c_stop();
    *val = v;
    return 1;
}

/* ------------------------------------------- 24 V input monitor U35 (Rev C): INA237 or INA228 */
#define INA24_ADDR      0x42
#define INA2X_CONFIG    0x00     /* bit 4 ADCRANGE: 1 = +-40.96 mV */
#define INA2X_ADC_CFG   0x01
#define INA2X_VSHUNT    0x04
#define INA2X_VBUS      0x05
#define INA2X_DEVICE_ID 0x3F     /* bits 15:4: 0x237 or 0x228 */
static uint8_t ina24_type;       /* 0x37, 0x28 or 0 (not found / not set up yet) */

static uint8_t ina24_setup(void)
{
    uint32_t id;
    if (!ina_read_n(INA24_ADDR, INA2X_DEVICE_ID, 2, &id)) return 0;
    uint8_t t = ((id >> 4) == 0x237) ? 0x37 : ((id >> 4) == 0x228) ? 0x28 : 0;
    if (!t) return 0;
    /* +-40.96 mV range: 4 A full scale on 10 mOhm. Continuous bus + shunt + temperature, 1052 us
     * conversions, 16 averages: a fresh result every ~50 ms, inside the 100 ms sampling period. */
    if (!ina_write(INA24_ADDR, INA2X_CONFIG, 0x0010) || !ina_write(INA24_ADDR, INA2X_ADC_CFG, 0xFB6A)) return 0;
    return t;
}
/* both parts as 20-bit counts (the INA237's 16-bit results shifted up by 4): then the shunt
 * reads 78.125 nV per count (7.8125 uA on 10 mOhm) and the bus 195.3125 uV per count */
static uint8_t ina24_read(uint16_t *mv, int16_t *ma)
{
    uint8_t n = (ina24_type == 0x28) ? 3 : 2;
    uint32_t rs, rb;
    if (!ina_read_n(INA24_ADDR, INA2X_VSHUNT, n, &rs) || !ina_read_n(INA24_ADDR, INA2X_VBUS, n, &rb)) return 0;
    int32_t sh, bus;
    if (n == 3) { sh = ((int32_t)(rs << 8)) >> 12; bus = (int32_t)(rb >> 4); }   /* sign-extend bits 23:4 */
    else        { sh = (int32_t)(int16_t)rs * 16; bus = (int32_t)(rb & 0x7FFF) * 16; }
    *ma = (int16_t)(sh / 128);                                  /* 7.8125 uA per count */
    *mv = (uint16_t)(((uint32_t)bus * 25UL) / 128UL);           /* 195.3125 uV per count */
    return 1;
}

/* ----------------------------------------------------------------- +24V on the ADC (PA4/AIN4) */
static void adc_init(void)
{
    VREF.CTRLA = VREF_ADC0REFSEL_2V5_gc;
    ADC0.CTRLB = ADC_SAMPNUM_ACC16_gc;
    ADC0.CTRLC = ADC_SAMPCAP_bm | ADC_REFSEL_INTREF_gc | ADC_PRESC_DIV16_gc;   /* 625 kHz */
    ADC0.MUXPOS = ADC_MUXPOS_AIN4_gc;
    ADC0.CTRLA = ADC_ENABLE_bm | ADC_RESSEL_10BIT_gc;
}
static uint16_t adc_sum(uint8_t mux)                          /* 16 samples accumulated, max 16368 */
{
    ADC0.MUXPOS = mux;
    uint16_t sum = 0;
    for (uint8_t i = 0; i < 2; i++) {                         /* the first result after a mux change is dropped */
        ADC0.COMMAND = ADC_STCONV_bm;
        while (!(ADC0.INTFLAGS & ADC_RESRDY_bm)) {}
        sum = ADC0.RES;
    }
    return sum;
}
static uint16_t v24_mv(void)
{
    uint32_t sum = adc_sum(ADC_MUXPOS_AIN4_gc);
    /* V24 = adc/1023 * 2.5 V * (47k + 4.3k) / 4.3k = sum * 1282500 / 703824, reduced by 12
     * so sum (max 16368) * 106875 stays below 2^32 */
    return (uint16_t)((sum * 106875UL) / 58652UL);
}

static uint16_t feed_mv(void) { return (uint16_t)((adc_sum(ADC_MUXPOS_AIN7_gc) * 2500UL) / 16368UL); }

/* PA7's ID resistor: read with the pull-up on, then off. In this order a feed that is still rising on
 * Rev D makes the step smaller, so it can't pass for a Rev C1. Leaves the pull-up on only if PA7 is open. */
static uint8_t pa7_probe(void)
{
    PORTA.PIN7CTRL = PORT_PULLUPEN_bm | PORT_ISC_INPUT_DISABLE_gc;
    _delay_ms(10);
    uint16_t on = (uint16_t)adc_sum(ADC_MUXPOS_AIN7_gc);
    PORTA.PIN7CTRL = PORT_ISC_INPUT_DISABLE_gc;
    _delay_ms(10);
    uint8_t pa7 = pa7_decode(on, (uint16_t)adc_sum(ADC_MUXPOS_AIN7_gc));
    if (pa7 == PA7_OPEN) PORTA.PIN7CTRL = PORT_PULLUPEN_bm | PORT_ISC_INPUT_DISABLE_gc;
    return pa7;
}

/* -------------------------------------------------------------------------- debug UART (J19) */
static void uart_init(void)
{
    PORTB.PIN2CTRL = PORT_PULLUPEN_bm;                       /* open-drain TX needs a pull-up */
    PORTB.DIRSET = PIN2_bm;
    USART0.BAUD = (uint16_t)((64UL * F_CPU) / (16UL * 115200UL));
    USART0.CTRLB = USART_TXEN_bm | USART_RXEN_bm | USART_ODME_bm;
}
static void uputc(char c) { while (!(USART0.STATUS & USART_DREIF_bm)) {} USART0.TXDATAL = (uint8_t)c; }
static void uputs(const char *s) { while (*s) uputc(*s++); }
static void uputu(uint32_t v) { char b[11]; uint8_t i = 0; do { b[i++] = (char)('0' + v % 10); v /= 10; } while (v); while (i) uputc(b[--i]); }
static void uputi(int32_t v) { if (v < 0) { uputc('-'); v = -v; } uputu((uint32_t)v); }
static void uputx(uint8_t v) { const char *h = "0123456789ABCDEF"; uputs("0x"); uputc(h[v >> 4]); uputc(h[v & 15]); }

/* ----------------------------------------------------------------------------- hub/FTDI reset */
static uint8_t resets;
static void do_reset(uint8_t hub, uint8_t ftdi)
{
    /* PC2/PC3 are released here, so the hub sees its CFG_SEL straps when it leaves reset */
    if (hub)  PORTC.DIRSET = PIN0_bm;                        /* HUB_MR_N low */
    if (ftdi) PORTC.DIRSET = PIN1_bm;                        /* FTDI_RST_N low */
    for (uint8_t i = 0; i < 20; i++) { _delay_ms(1); __asm__ __volatile__("wdr"); }
    PORTC.DIRCLR = PIN0_bm;                                   /* hub first, then the FTDIs */
    _delay_ms(2);
    PORTC.DIRCLR = PIN1_bm;
    resets++;
}

/* -------------------------------------------------------------------------- hub EEPROM (hub.h) */
static void hub_wait_ms(void) { _delay_ms(1); __asm__ __volatile__("wdr"); }

static uint8_t hub_bus_up(void)                              /* rail up, hub out of reset, bus idle */
{
    return (PORTC.IN & (PIN0_bm | HSDA | HSCL)) == (PIN0_bm | HSDA | HSCL);
}
/* Make the EEPROM match this board. The hub only uses the bus right after a reset, so reading needs no reset. */
static uint8_t hub_check(uint8_t board, uint8_t force)
{
    bus = &PORTC; bsda = HSDA; bscl = HSCL;
    uint8_t is = hub_classify(board), ret;
    __asm__ __volatile__("wdr");
    if (is == EE_SAME) ret = HUB_OK;
    else if (is == EE_NO_ANSWER) ret = HUB_ERROR;
    else if (is == EE_FOREIGN && !force) ret = HUB_FOREIGN;
    else {
        PORTC.DIRSET = PIN0_bm;                              /* HUB_MR_N low: the hub lets go of the bus */
        hub_wait_ms();
        ret = hub_write(board) ? HUB_OK : HUB_ERROR;
        sda_hi(); scl_hi();
        do_reset(1, 1);                                      /* the hub starts again with the new contents */
    }
    bus = &PORTA; bsda = ISDA; bscl = ISCL;
    return ret;
}

/* ------------------------------------------------------- board number and serial number (USERROW) */
static void userrow_read(uint8_t off, uint8_t *v, uint8_t n)
{
    for (uint8_t i = 0; i < n; i++) v[i] = ((volatile uint8_t *)USER_SIGNATURES_START)[off + i];
}
static uint8_t userrow_write(uint8_t off, const uint8_t *v, uint8_t n)   /* the whole page, the rest unchanged */
{
    volatile uint8_t *ur = (volatile uint8_t *)USER_SIGNATURES_START;
    uint8_t page[USER_SIGNATURES_SIZE], i, same = 1;
    userrow_read(0, page, sizeof page);
    for (i = 0; i < n; i++) if (page[off + i] != v[i]) { page[off + i] = v[i]; same = 0; }
    if (same) return 1;
    while (NVMCTRL.STATUS & (NVMCTRL_EEBUSY_bm | NVMCTRL_FBUSY_bm)) {}
    for (i = 0; i < sizeof page; i++) ur[i] = page[i];
    _PROTECTED_WRITE_SPM(NVMCTRL.CTRLA, NVMCTRL_CMD_PAGEERASEWRITE_gc);
    while (NVMCTRL.STATUS & (NVMCTRL_EEBUSY_bm | NVMCTRL_FBUSY_bm)) {}
    for (i = 0; i < n; i++) if (ur[off + i] != v[i]) return 0;
    return 1;
}

/* ------------------------------------------------------------------------------------- main */
int main(void)
{
    _PROTECTED_WRITE(CLKCTRL.MCLKCTRLB, CLKCTRL_PDIV_2X_gc | CLKCTRL_PEN_bm);   /* 20 -> 10 MHz */
    uint8_t cause = RSTCTRL.RSTFR;
    RSTCTRL.RSTFR = cause;
    _PROTECTED_WRITE(WDT.CTRLA, WDT_PERIOD_1KCLK_gc);                          /* ~1 s watchdog */

    /* pins: everything starts as input with OUT = 0, so "output" means "pull low" (open-drain) */
    PORTA.OUTCLR = PIN1_bm | PIN2_bm | ISDA | ISCL;
    PORTA.DIRSET = PIN1_bm;                                   /* status LED */
    PORTA.PIN4CTRL = PORT_ISC_INPUT_DISABLE_gc;               /* ADC input */
    PORTA.PIN7CTRL = PORT_PULLUPEN_bm;                        /* PA7: open, Rev C1's ID or Rev D's FEED_SENSE */
    PORTC.OUTCLR = PIN0_bm | PIN1_bm | PIN2_bm | PIN3_bm;     /* resets and hub bus released */
    PORTC.DIRCLR = PIN0_bm | PIN1_bm | PIN2_bm | PIN3_bm;

    const uint8_t straps = (uint8_t)(((PORTB.IN & PIN5_bm) ? 2 : 0) | ((PORTB.IN & PIN4_bm) ? 1 : 0));
    uint8_t board = board_index(USERROW.USERROW2, straps);
    uint8_t addr = (uint8_t)(0x30 + board);
    uint8_t uid[UID_LEN];
    for (uint8_t i = 0; i < UID_LEN; i++) uid[i] = (&SIGROW.SERNUM0)[i];
    uint8_t marked = USERROW.USERROW0;
    if (marked < 'A' || marked > 'Z') marked = 0;

    TCB0.CCMP = (uint16_t)(F_CPU / 1000 - 1);
    TCB0.CTRLB = TCB_CNTMODE_INT_gc;
    TCB0.INTCTRL = TCB_CAPT_bm;
    TCB0.CTRLA = TCB_CLKSEL_CLKDIV1_gc | TCB_ENABLE_bm;

    adc_init();
    uint8_t pa7 = pa7_probe();
    uint8_t u35_fitted = u35_expected(marked, USERROW.USERROW1, pa7);
    uint8_t has_feeds = feeds_fitted(marked, USERROW.USERROW1, pa7);
    if (has_feeds) PORTA.PIN7CTRL = PORT_ISC_INPUT_DISABLE_gc;    /* analog input, pull-up off */
    uint8_t hw_info = (marked ? HWI_MARKED : 0) | (mark_wrong(marked, pa7) ? HWI_MISMATCH : 0)
                    | (pa7 == PA7_ID_C1 ? HWI_ID_C1 : 0);
    uint8_t hw_rev = board_rev(marked, pa7);
    uint8_t serial[SERIAL_LEN];
    userrow_read(UR_SERIAL, serial, SERIAL_LEN);
    uart_init();
    twi_target_init(addr);
    sei();

    uputs("\r\nconsole-server housekeeping fw "); uputx(FW_VERSION);
    uputs(" board "); uputu(board + 1u); uputs(" i2c "); uputx(addr);
    uputs(" reset cause "); uputx(cause);
    uputs(" rev "); uputc((char)hw_rev);
    if (hw_rev == 'C' && pa7 == PA7_ID_C1) uputc('1');
    if (!marked) uputs(" (detected)");
    if (hw_info & HWI_MISMATCH) uputs(" MARK DOES NOT MATCH THE BOARD");
    if (!u35_fitted) uputs(" u35 not fitted");
    uint16_t sn = serial_get(serial);
    if (sn) {
        uputs(" serial TKOC-"); uputc((char)serial[0]); if (serial[0] == 'C') uputc('1');
        uputc('-');
        for (uint16_t d = 1000; d; d /= 10) uputc((char)('0' + sn / d % 10));
    }
    uputs("\r\n");

    uint8_t latch = 0, last_cmd = 0, req_prev = 0;
    uint16_t v24 = 0, v5 = 0, v33 = 0, v24in = 0, p24 = 0;
    int16_t i5 = 0, i33 = 0, i24 = 0;
    uint8_t st2 = 0;
    uint16_t feed = 0;
    struct feeds feeds = {0, 0, 0, 0};
    uint32_t next_sample = 0, blink_until = 0;
    uint8_t hub_cfg = HUB_UNKNOWN, hub_up = 0, hub_down = 0;

    for (;;) {
        __asm__ __volatile__("wdr");
        uint32_t now = millis();

        /* RESET_REQ: rising edge from the Pi resets hub + FTDIs */
        uint8_t req = (PORTA.IN & PIN3_bm) != 0;
        if (req && !req_prev) do_reset(1, 1);
        req_prev = req;

        uint8_t cmd = pending_cmd;
        if (cmd) {
            pending_cmd = 0;
            if (cmd == CMD_RESET_ALL) do_reset(1, 1);
            else if (cmd == CMD_RESET_HUB) do_reset(1, 0);
            else if (cmd == CMD_RESET_FTDI) do_reset(0, 1);
            else if (cmd == CMD_WRITE_HUB) { if (hub_bus_up()) hub_cfg = hub_check(board, 1); }
            else if (cmd == CMD_CLEAR_ALERT) { latch = 0; feeds.seen = feeds.live; }
            last_cmd = cmd;
        }

        if (sel_ready) {
            uint8_t f[SEL_LEN];
            for (uint8_t i = 0; i < SEL_LEN; i++) f[i] = sel[i];
            sel_ready = 0;
            uint8_t v = f[UID_LEN + 1], ur;
            switch (sel_action(f, uid)) {
            case SEL_BOARD:
                ur = v ? v : 0xFF;
                if (userrow_write(UR_BOARD, &ur, 1)) {
                    board = board_index(USERROW.USERROW2, straps);
                    while (twi_busy && millis() - now < 50) {}
                    TWI0.SADDR = (uint8_t)((0x30 + board) << 1);
                    hub_cfg = HUB_UNKNOWN;                   /* its serial number holds the board number */
                    hub_up = 0;
                }
                break;
            case SEL_SERIAL: {
                uint8_t new_[SERIAL_LEN];
                uint16_t n = (uint16_t)(((uint16_t)(f[UID_LEN] & 0x7F) << 8) | v);
                if (serial_make(serial, hw_rev, hw_info & HWI_MISMATCH, n, new_)) userrow_write(UR_SERIAL, new_, SERIAL_LEN);
                userrow_read(UR_SERIAL, serial, SERIAL_LEN);
                break;
            }
            case SEL_BLINK: blink_until = now + v * 1000UL; break;
            case SEL_QUIET: cli(); quiet_ms = (uint16_t)(v * 10u); sei(); break;
            default: break;
            }
        }

        uint8_t st = 0;
        if (now >= next_sample) {                             /* sample the rails every 100 ms */
            next_sample = now + 100;
            /* hub EEPROM: once, when its bus has been idle for 1 s; again after the rail has been off */
            if (hub_bus_up()) {
                hub_down = 0;
                if (hub_up < 10) hub_up++;
                else if (hub_cfg == HUB_UNKNOWN) hub_cfg = hub_check(board, 0);
            } else if (++hub_down >= 5) {
                hub_down = 5;
                hub_up = 0;
                hub_cfg = HUB_UNKNOWN;
            }
            v24 = v24_mv();
            int16_t r;
            if (ina_read(0x40, 0x02, &r)) v5 = (uint16_t)(((uint16_t)r >> 3) * 4u); else v5 = 0, st |= ST_INA5_FAIL;
            if (ina_read(0x40, 0x01, &r)) i5 = (int16_t)(r * 2);   /* 10 uV / 5 mOhm = 2 mA */
            if (ina_read(0x41, 0x02, &r)) v33 = (uint16_t)(((uint16_t)r >> 3) * 4u); else v33 = 0, st |= ST_INA33_FAIL;
            if (ina_read(0x41, 0x01, &r)) i33 = r;                 /* 10 uV / 10 mOhm = 1 mA */
            /* U35: set it up again whenever it has dropped off the bus; skipped when not fitted */
            if (u35_fitted) {
                if (!ina24_type) ina24_type = ina24_setup();
                if (!ina24_type || !ina24_read(&v24in, &i24)) { ina24_type = 0; v24in = 0; i24 = 0; }
                st2 = ina24_type ? 0 : ST2_INA24_FAIL;
            } else {
                st2 = 0;
            }
            int32_t pin = ((int32_t)v24in * i24) / 1000;           /* mW */
            p24 = (pin > 0) ? (uint16_t)(pin / 10) : 0;
            /* both bucks run from +24V, so their outputs cannot exceed the input; check above 2 W */
            int32_t pout = ((int32_t)v5 * i5 + (int32_t)v33 * i33) / 1000;
            if (ina24_type && pin > 2000 && pout > pin + pin / 20) st2 |= ST2_PWR_IMPLAUSIBLE;
            if (has_feeds) {
                feed = feed_mv();
                feeds_update(&feeds, feeds_decode(feed, v24));
                if (feeds_lost(&feeds)) st2 |= ST2_FEED_LOST;
            }
        } else {
            st |= snap[snap_active][REG_STATUS] & (ST_INA5_FAIL | ST_INA33_FAIL);
        }
        if (v24 < 20000) st |= ST_V24_LOW;
        if (v24 > 28000) st |= ST_V24_HIGH;
        if (v5 < 4750 || v5 > 5350) st |= ST_V5_BAD;
        if (v33 < 3135 || v33 > 3465) st |= ST_V33_BAD;
        if (req) st |= ST_RESET_REQ;

        latch |= st & alert_mask;
        if (latch) { PORTA.DIRSET = PIN2_bm; st |= ST_ALERT; }   /* ALERT low */
        else PORTA.DIRCLR = PIN2_bm;

        /* heartbeat: 100 ms flash each second, fast blink while ALERT is active, faster for SEL_BLINK */
        uint16_t ph = (uint16_t)(now % 1000);
        uint8_t led = latch ? ((now / 125) & 1) : (ph < 100);
        if (now < blink_until) led = (now / 50) & 1;
        if (led) PORTA.OUTSET = PIN1_bm; else PORTA.OUTCLR = PIN1_bm;

        /* fill the inactive snapshot, then make it the one new transactions read */
        uint8_t nb = snap_active ^ 1;
        if (!(twi_busy && twi_buf == nb)) {
            volatile uint8_t *s = snap[nb];
            uint32_t up = now / 1000;
            s[REG_WHO_AM_I] = WHO_AM_I;
            s[REG_FW_VERSION] = FW_VERSION;
            s[REG_BOARD] = board;
            s[REG_STATUS] = st;
            s[REG_ALERT_LATCH] = latch;
            s[REG_ALERT_MASK] = alert_mask;
            s[REG_V24_MV] = (uint8_t)v24;  s[REG_V24_MV + 1] = (uint8_t)(v24 >> 8);
            s[REG_V5_MV] = (uint8_t)v5;    s[REG_V5_MV + 1] = (uint8_t)(v5 >> 8);
            s[REG_I5_MA] = (uint8_t)i5;    s[REG_I5_MA + 1] = (uint8_t)((uint16_t)i5 >> 8);
            s[REG_V33_MV] = (uint8_t)v33;  s[REG_V33_MV + 1] = (uint8_t)(v33 >> 8);
            s[REG_I33_MA] = (uint8_t)i33;  s[REG_I33_MA + 1] = (uint8_t)((uint16_t)i33 >> 8);
            for (uint8_t k = 0; k < 4; k++) s[REG_UPTIME_S + k] = (uint8_t)(up >> (8 * k));
            s[REG_RESETS] = resets;
            s[REG_RESET_CAUSE] = cause;
            s[REG_STATUS2] = st2;
            s[REG_INA24_ID] = ina24_type;
            s[REG_CMD] = last_cmd;
            s[REG_HW_REV] = hw_rev;
            s[REG_V24IN_MV] = (uint8_t)v24in;  s[REG_V24IN_MV + 1] = (uint8_t)(v24in >> 8);
            s[REG_I24_MA] = (uint8_t)i24;      s[REG_I24_MA + 1] = (uint8_t)((uint16_t)i24 >> 8);
            s[REG_P24_10MW] = (uint8_t)p24;    s[REG_P24_10MW + 1] = (uint8_t)(p24 >> 8);
            s[REG_FEEDS] = has_feeds ? (uint8_t)(0x80 | (feeds.seen << 4) | feeds.live) : 0;
            s[REG_HW_INFO] = hw_info;
            s[REG_FEED_MV] = (uint8_t)feed;    s[REG_FEED_MV + 1] = (uint8_t)(feed >> 8);
            s[REG_BOARD_SRC] = board_index(USERROW.USERROW2, 0xFF) != 0xFF;
            s[REG_HUB_CFG] = hub_cfg;
            for (uint8_t k = 0; k < UID_LEN; k++) s[REG_UID + k] = uid[k];
            uint16_t sno = serial_get(serial);
            s[REG_SERIAL] = sno ? serial[0] : 0;
            s[REG_SERIAL + 1] = (uint8_t)sno;  s[REG_SERIAL + 2] = (uint8_t)(sno >> 8);
            snap_active = nb;
        }

        /* debug UART: 's' prints the status line */
        if (USART0.STATUS & USART_RXCIF_bm) {
            char c = (char)USART0.RXDATAL;
            if (c == 's') {
                uputs("24V "); uputu(v24); uputs(" mV  5V "); uputu(v5); uputs(" mV "); uputi(i5);
                uputs(" mA  3V3 "); uputu(v33); uputs(" mV "); uputi(i33); uputs(" mA  status ");
                uputx(st); uputs(" latch "); uputx(latch); uputs("\r\n");
                uputs("24V in "); if (ina24_type) { uputu(v24in); uputs(" mV "); uputi(i24); uputs(" mA ");
                uputu(p24 * 10UL); uputs(" mW  type "); uputx(ina24_type); } else uputs("U35 not found");
                uputs("  status2 "); uputx(st2); uputs("\r\n");
                if (has_feeds) {
                    uputs("feed A "); uputs((feeds.live & FEED_A) ? "on" : "off");
                    uputs("  B "); uputs((feeds.live & FEED_B) ? "on" : "off");
                    uputs("  sense "); uputu(feed); uputs(" mV\r\n");
                }
            }
        }
    }
}
