/*
 * Power Switch 16 firmware: ATtiny3216 (U3). The logic is in power.h, this file is the chip.
 *
 * Pins:  PA0 UPDI   PA1 SER    PA2 QBACK  PA3 SRCLK  PA4 RCLK   PA5 OE_N (pulled up: relays off)
 *        PA6 CT_A   PA7 CT_B   PB5 VMID   PB4 SENSE24           PB3 RX, PB2 TX: J6, 115200 baud
 *        PB1 SDA    PB0 SCL    PC0 LED    PC1 spare (TP1)       PC2, PC3 address jumpers JP1, JP2
 *
 * I2C at 0x34 + JP1 + 2 x JP2, 100 kHz. Reads come from a finished copy, so they never wait for a calculation.
 */
#define F_CPU 10000000UL
#include <avr/io.h>
#include <avr/interrupt.h>
#include <util/delay.h>
#include "power.h"

#define FW_VERSION 0x01
#define WHO_AM_I   0xC6
#ifndef MODEL
#define MODEL 16                                      /* 32: for the two chips of a Power Switch 32 (see Makefile) */
#endif
#define STR2(x) #x
#define STR(x) STR2(x)
#define WDR() __asm__ __volatile__("wdr")
#define ADC_PAIRS  333                                /* 333 x 600 us = 199.8 ms: ten periods of 50 Hz, twelve of 60 Hz */

static volatile uint8_t snap[2][REG_COUNT], snap_active;
static volatile struct i2c bus;

/* ------------------------------------------------------------------ 1 ms clock */
static volatile uint32_t ms;
ISR(TCB0_INT_vect) { TCB0.INTFLAGS = TCB_CAPT_bm; ms++; }
static uint32_t millis(void) { uint8_t s = SREG; cli(); uint32_t t = ms; SREG = s; return t; }

/* ------------------------------------------------------------------ measuring, one conversion every 200 us: A, B, (24 V or reference) */
struct acc { int32_t sum[2]; uint32_t sq[2]; uint16_t v24, ref; };
static struct acc run;
static volatile struct acc done;
static volatile uint8_t done_new;
ISR(TCB1_INT_vect)
{
    static uint8_t slot;
    static uint16_t pairs;
    TCB1.INTFLAGS = TCB_CAPT_bm;
    uint16_t r = ADC0.RES;                            /* started 200 us ago, takes about 50 us */
    uint8_t next;
    if (slot < 2) {
        int16_t d = (int16_t)(r - ADC_MID);
        run.sum[slot] += d;
        run.sq[slot] += (uint32_t)((int32_t)d * d);
        next = slot ? ((pairs & 1) ? ADC_MUXPOS_INTREF_gc : ADC_MUXPOS_AIN9_gc) : ADC_MUXPOS_AIN7_gc;
        slot++;
    } else {
        if (pairs & 1) run.ref = r; else run.v24 = r;
        next = ADC_MUXPOS_AIN6_gc;
        slot = 0;
        if (++pairs == ADC_PAIRS) {
            pairs = 0;
            if (!done_new) {
                for (uint8_t i = 0; i < 2; i++) { done.sum[i] = run.sum[i]; done.sq[i] = run.sq[i]; }
                done_new = 1;
            }
            for (uint8_t i = 0; i < 2; i++) { run.sum[i] = 0; run.sq[i] = 0; }
        }
        done.v24 = run.v24; done.ref = run.ref;       /* these two are fresh every 1.2 ms */
    }
    ADC0.MUXPOS = next;
    ADC0.COMMAND = ADC_STCONV_bm;
}
static void adc_start(void)
{
    PORTA.PIN6CTRL = PORTA.PIN7CTRL = PORTB.PIN4CTRL = PORTB.PIN5CTRL = PORT_ISC_INPUT_DISABLE_gc;
    VREF.CTRLA = VREF_ADC0REFSEL_2V5_gc;
    VREF.CTRLB |= VREF_ADC0REFEN_bm;                  /* always on, it is measured to find VDD */
    ADC0.CTRLB = ADC_SAMPNUM_ACC4_gc;
    ADC0.CTRLC = ADC_SAMPCAP_bm | ADC_REFSEL_VDDREF_gc | ADC_PRESC_DIV8_gc;   /* 1.25 MHz */
    ADC0.CTRLA = ADC_ENABLE_bm | ADC_RESSEL_10BIT_gc;
    ADC0.MUXPOS = ADC_MUXPOS_AIN6_gc;
    ADC0.COMMAND = ADC_STCONV_bm;
    TCB1.CCMP = (uint16_t)(F_CPU / 5000 - 1);
    TCB1.CTRLB = TCB_CNTMODE_INT_gc;
    TCB1.INTCTRL = TCB_CAPT_bm;
    TCB1.CTRLA = TCB_CLKSEL_CLKDIV1_gc | TCB_ENABLE_bm;
}

/* ------------------------------------------------------------------ I2C to the Pi */
ISR(TWI0_TWIS_vect)
{
    static uint8_t sent;
    uint8_t s = TWI0.SSTATUS;
    if (s & (TWI_COLL_bm | TWI_BUSERR_bm)) {          /* trouble on the bus: forget this one */
        TWI0.SSTATUS = TWI_COLL_bm | TWI_BUSERR_bm;
        TWI0.SCTRLB = TWI_SCMD_COMPTRANS_gc;
        bus.got = 0; bus.busy = 0;
    } else if (s & TWI_APIF_bm) {
        if (s & TWI_AP_bm) { i2c_begin(&bus, snap_active); sent = 0; TWI0.SCTRLB = TWI_SCMD_RESPONSE_gc; }
        else { i2c_end(&bus); TWI0.SCTRLB = TWI_SCMD_COMPTRANS_gc; }
    } else if (s & TWI_DIF_bm) {
        if (!(s & TWI_DIR_bm)) { i2c_got(&bus, TWI0.SDATA); TWI0.SCTRLB = TWI_SCMD_RESPONSE_gc; }
        else if (sent && (s & TWI_RXACK_bm)) TWI0.SCTRLB = TWI_SCMD_COMPTRANS_gc;
        else {
            uint8_t p = bus.ptr;
            TWI0.SDATA = p < REG_COUNT ? snap[bus.buf][p] : 0xFF;
            bus.ptr = p + 1; sent = 1;
            TWI0.SCTRLB = TWI_SCMD_RESPONSE_gc;
        }
    }
}

/* ------------------------------------------------------------------ relay drivers */
static uint8_t spi(uint8_t v) { SPI0.DATA = v; while (!(SPI0.INTFLAGS & SPI_IF_bm)) {} return SPI0.DATA; }
/* Shift the pattern in twice: the second time the first one comes back out. Only then hand it to the relays.
 * 0: it came back wrong, the relays keep what they had. */
static uint8_t chain_write(uint16_t on)
{
    uint8_t b[2], r0, r1;
    chain_bytes(on, b);
    spi(b[0]); spi(b[1]);
    r0 = spi(b[0]); r1 = spi(b[1]);
    if (r0 != b[0] || r1 != b[1]) return 0;
    PORTA.OUTSET = PIN4_bm; _delay_us(1); PORTA.OUTCLR = PIN4_bm;
    return 1;
}
/* both patterns, so a wire stuck at 0 or 1 is found; the relays see nothing of it, their outputs are off */
static uint8_t chain_test(void)
{
    PORTA.OUTSET = PIN5_bm;
    return chain_write(0x5AC3) && chain_write(0xA53C) && chain_write(0);
}

/* ------------------------------------------------------------------ EEPROM */
#define EE ((volatile uint8_t *)EEPROM_START)
static void ee_write(uint8_t slot, const uint8_t *rec)
{
    while (NVMCTRL.STATUS & NVMCTRL_EEBUSY_bm) {}
    for (uint8_t i = 0; i < REC_LEN; i++) EE[(uint16_t)slot * REC_LEN + i] = rec[i];
    uint8_t s = SREG; cli();
    _PROTECTED_WRITE_SPM(NVMCTRL.CTRLA, NVMCTRL_CMD_PAGEERASEWRITE_gc);   /* only the bytes just loaded */
    SREG = s;
}

/* ------------------------------------------------------------------ text on J6 */
static void uputc(char c) { while (!(USART0.STATUS & USART_DREIF_bm)) {} USART0.TXDATAL = (uint8_t)c; }
static void uputs(const char *s) { while (*s) uputc(*s++); }
static void uputu(uint32_t v) { char b[11]; uint8_t i = 0; do { b[i++] = (char)('0' + v % 10); v /= 10; } while (v); while (i) uputc(b[--i]); }
static void uputx(uint8_t v) { const char *h = "0123456789ABCDEF"; uputs("0x"); uputc(h[v >> 4]); uputc(h[v & 15]); }
static void uputo(uint16_t v) { for (uint8_t i = 0; i < 16; i++) { if (i == 8) uputc(' '); uputc((v >> i) & 1 ? '1' : '-'); } }

static void put16(volatile uint8_t *s, uint8_t r, uint16_t v) { s[r] = (uint8_t)v; s[r + 1] = (uint8_t)(v >> 8); }

int main(void)
{
    PORTA.OUTSET = PIN5_bm; PORTA.DIRSET = PIN5_bm;                             /* first of all: relays off */
    _PROTECTED_WRITE(CLKCTRL.MCLKCTRLB, CLKCTRL_PDIV_2X_gc | CLKCTRL_PEN_bm);   /* 20 -> 10 MHz */
    uint8_t cause = RSTCTRL.RSTFR;
    RSTCTRL.RSTFR = cause;
    _PROTECTED_WRITE(WDT.CTRLA, WDT_PERIOD_1KCLK_gc);                           /* about 1 s */

    PORTA.DIRSET = PIN1_bm | PIN3_bm | PIN4_bm;
    PORTC.DIRSET = PIN0_bm;
    PORTC.PIN1CTRL = PORTC.PIN2CTRL = PORTC.PIN3CTRL = PORT_PULLUPEN_bm;
    PORTB.PIN3CTRL = PORT_PULLUPEN_bm;
    PORTB.OUTSET = PIN2_bm; PORTB.DIRSET = PIN2_bm;
    USART0.BAUD = (uint16_t)((64UL * F_CPU) / (16UL * 115200UL));
    USART0.CTRLB = USART_TXEN_bm | USART_RXEN_bm;
    SPI0.CTRLB = SPI_SSD_bm | SPI_MODE_0_gc;                                    /* PA4 is ours, not a select input */
    SPI0.CTRLA = SPI_MASTER_bm | SPI_PRESC_DIV16_gc | SPI_ENABLE_bm;            /* 625 kHz */

    TCB0.CCMP = (uint16_t)(F_CPU / 1000 - 1);
    TCB0.CTRLB = TCB_CNTMODE_INT_gc;
    TCB0.INTCTRL = TCB_CAPT_bm;
    TCB0.CTRLA = TCB_CLKSEL_CLKDIV1_gc | TCB_ENABLE_bm;
    adc_start();
    _delay_ms(5);                                                               /* the pull-ups of the jumpers, the drivers' supply */
    const uint8_t board = (uint8_t)((PORTC.IN & PIN2_bm ? 0 : 1) | (PORTC.IN & PIN3_bm ? 0 : 2));
    const uint8_t addr = (uint8_t)(0x34 + board);

    /* the saved state */
    uint8_t ee[REC_N * REC_LEN], rec[REC_LEN], seq = 0, slot = 0;
    for (uint16_t i = 0; i < sizeof ee; i++) ee[i] = EE[i];
    int8_t newest = rec_newest(ee);
    const uint8_t no_memory = newest < 0;
    if (!no_memory) { seq = ee[(uint16_t)newest * REC_LEN]; slot = (uint8_t)newest; }
    static struct pw p;
    pw_init(&p, 0, board, no_memory ? 0 : ee + (uint16_t)newest * REC_LEN);
    rec_make(rec, seq, p.wanted, p.set);                                        /* what we last saved or started with */

    TWI0.SADDR = (uint8_t)(addr << 1);
    TWI0.SCTRLA = TWI_DIEN_bm | TWI_APIEN_bm | TWI_PIEN_bm | TWI_ENABLE_bm;
    sei();
    uputs("\r\npower switch " STR(MODEL) " fw "); uputx(FW_VERSION); uputs(" i2c "); uputx(addr); uputs(" reset cause "); uputx(cause);
    if (no_memory) uputs(" no saved state"); uputs("\r\n");

    uint8_t ready = 0, chain_err = 0, cmd_n = 0, cmd_res = RES_NONE, dirty = 0;
    uint16_t latched = 0, ma[2] = {0, 0}, v24 = 0, vdd = 3280;
    uint32_t next_chain = 100, next_refresh = 0, save_at = 0, blink_until = 0;  /* 100 ms: 24 V and the ADC have settled */

    for (;;) {
        WDR();
        uint32_t now = millis();

        /* measurements */
        uint8_t s = SREG; cli();
        uint16_t raw24 = done.v24, ref = done.ref;
        SREG = s;
        if (ref) vdd = vdd_mv(ref);
        v24 = v24_mv(raw24, vdd);
        if (done_new) {
            for (uint8_t i = 0; i < 2; i++) ma[i] = rms_ma(done.sum[i], done.sq[i], ADC_PAIRS, vdd);
            done_new = 0;
        }

        /* commands */
        if (bus.ready) {
            uint8_t f[FRAME_LEN], b = 0;
            for (uint8_t i = 0; i < FRAME_LEN; i++) f[i] = bus.frame[i];
            bus.ready = 0;
            cmd_res = pw_command(&p, now, addr, f, &b);
            if (b) blink_until = now + b * 1000UL;
            cmd_n++;
        }

        /* relay drivers: tested before they get power, then written on every change and once a second */
        if (!ready && reached(now, next_chain)) {
            if (chain_test()) { ready = 1; latched = 0; next_refresh = now; PORTA.OUTCLR = PIN5_bm; }
            else { if (chain_err < 255) chain_err++; next_chain = now + 1000; }
        }
        uint16_t on = pw_step(&p, now, v24, ma, ready);
        if (ready && (on != latched || reached(now, next_refresh))) {
            uint8_t ok = 0;
            for (uint8_t i = 0; i < 3 && !ok; i++) ok = chain_write(on);
            if (ok) latched = on;
            else {                                    /* three times wrong: all off, and test again in a second */
                PORTA.OUTSET = PIN5_bm; ready = 0; latched = 0; next_chain = now + 1000;
                if (chain_err < 255) chain_err++;
            }
            next_refresh = now + 1000;
        }

        /* save 2 s after the last change, and only while the supply is good */
        uint8_t same = rec[1] == (uint8_t)p.wanted && rec[2] == (uint8_t)(p.wanted >> 8);
        for (uint8_t i = 0; i < SET_N; i++) if (rec[3 + i] != p.set[i]) same = 0;
        if (same) dirty = 0;
        else if (!dirty) { dirty = 1; save_at = now + 2000; }
        else if (reached(now, save_at) && v24 >= V24_ON_MV) {
            slot = (uint8_t)((slot + 1) % REC_N);
            rec_make(rec, ++seq, p.wanted, p.set);
            ee_write(slot, rec);
            dirty = 0;
        }

        /* status, LED: a short flash every second, fast when something is wrong, faster to find the board */
        uint8_t st = 0;
        if (v24 < V24_ON_MV) st |= ST_V24_LOW;
        if (!ready && chain_err) st |= ST_CHAIN;
        st |= (uint8_t)(p.blocked << 2);
        if (p.wanted != p.on) st |= ST_WAITING;
        if (no_memory) st |= ST_NO_MEMORY;
        uint8_t led = (st & (ST_V24_LOW | ST_CHAIN | ST_LIMIT_A | ST_LIMIT_B)) ? (now >> 7) & 1 : now % 1000 < 100;
        if (blink_until) { if (reached(now, blink_until)) blink_until = 0; else led = (now >> 5) & 1; }
        if (led) PORTC.OUTSET = PIN0_bm; else PORTC.OUTCLR = PIN0_bm;

        /* a new copy for the Pi, in the buffer nobody is reading */
        uint8_t nb = snap_active ^ 1;
        if (!(bus.busy && bus.buf == nb)) {
            volatile uint8_t *r = snap[nb];
            uint32_t up = now / 1000;
            r[REG_WHO] = WHO_AM_I; r[REG_FW] = FW_VERSION; r[REG_BOARD] = board; r[REG_STATUS] = st;
            put16(r, REG_WANTED, p.wanted); put16(r, REG_ON, latched); put16(r, REG_CYC, p.cyc);
            put16(r, REG_IA, ma[0]); put16(r, REG_IB, ma[1]); put16(r, REG_V24, v24); put16(r, REG_VDD, vdd);
            for (uint8_t i = 0; i < 4; i++) { r[REG_UPTIME + i] = (uint8_t)(up >> (8 * i)); r[REG_SET + i] = p.set[i]; }
            r[REG_CMD_N] = cmd_n; r[REG_CMD_RES] = cmd_res; r[REG_RESET_CAUSE] = cause; r[REG_CHAIN_ERR] = chain_err;
#if MODEL != 16
            r[REG_MODEL] = MODEL;
#endif
            for (uint8_t i = 0; i < 16; i++) r[REG_RISE + i] = p.rise[i];
            for (uint8_t i = 0; i < 10; i++) r[REG_UID + i] = (&SIGROW.SERNUM0)[i];
            snap_active = nb;
        }

        if ((USART0.STATUS & USART_RXCIF_bm) && USART0.RXDATAL == 's') {
            uputs("wanted "); uputo(p.wanted); uputs("\r\non     "); uputo(latched);
            uputs("\r\nA "); uputu(ma[0]); uputs(" mA  B "); uputu(ma[1]); uputs(" mA  24V "); uputu(v24); uputs(" mV  vdd "); uputu(vdd);
            uputs(" mV  status "); uputx(st); uputs(" chain errors "); uputu(chain_err); uputs("\r\n");
        }
    }
}
