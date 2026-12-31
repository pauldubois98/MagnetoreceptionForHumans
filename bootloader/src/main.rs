//! Bootloader for the compass: Arduino Nano (ATmega328P, 16 MHz crystal).
//!
//! Accepts a new program from USB (D0/D1, works with avrdude -c arduino) or from the
//! Bluetooth module on D8 (receive) and D9 (send), at any speed from 2400 to 57600 baud:
//! the speed is measured on the first byte of each connection.
//!
//! After a reset it listens for 1 s, or 8 s if the program asked for an update by a
//! watchdog reset, then starts the program.
//!
//! An interrupted update can always be repeated. Before the first change, page 0 is
//! moved to RAM and erased; it is written back only at the end. While it is missing,
//! the bootloader never starts the program and waits for an update.
//!
//! Protocol: STK500v1, plus 0x43 n 0x20, which returns the CRC-32 (little endian) of n
//! flash pages from the current address, so only the pages that differ need sending.
//!
//! To fit in 2 KB, variables have fixed addresses, and every error (silence, or a byte
//! that makes no sense) jumps to `again`, which waits for a new connection.
#![no_std]
#![no_main]
#![feature(asm_experimental_arch)]

use core::arch::{asm, global_asm};
use core::ptr::{read_volatile, write_volatile};

const PINB: u16 = 0x23;
const DDRB: u16 = 0x24;
const PORTB: u16 = 0x25;
const PIND: u16 = 0x29;
const DDRD: u16 = 0x2A;
const PORTD: u16 = 0x2B;
const TIFR1: u16 = 0x36;
const EECR: u16 = 0x3F;
const EEDR: u16 = 0x40;
const EEARL: u16 = 0x41;
const EEARH: u16 = 0x42;
const SPMCSR: u16 = 0x57;
const TCCR1B: u16 = 0x81;
const TCNT1H: u16 = 0x85;
const TCNT1L: u16 = 0x84;

// Variables. The first three are spare registers, quick to reach.
const HELD: u16 = 0x3E; // 1: page 0 is in FIRST, and erased in flash
const LIMIT: u16 = 0x4A; // longest silence, in units of 65 ms
const LINK: u16 = 0x4B; // PINB (Bluetooth) or PIND (USB)
const FIRST: u16 = 0x100; // 128 bytes
const BUFFER: u16 = 0x180; // 128 bytes
const BIT: u16 = 0x200; // 16 bits: timer cycles per bit
const SILENCE: u16 = 0x202; // 16 bits: high byte in units of 65 ms
const ADDRESS: u16 = 0x204; // 16 bits: in bytes

// The same bits for both links: D8 and D9 on port B, D0 and D1 on port D
const RX: u8 = 1 << 0;
const TX: u8 = 1 << 1;
const LED: u8 = 1 << 5; // D13

const PAGE: u8 = 128;
const BOOT: u16 = 0x7800; // this program: never written
const SHORT: u8 = 16; // 1 s
const LONG: u8 = 122; // 8 s

const INSYNC: u8 = 0x14;
const OK: u8 = 0x10;
const FAILED: u8 = 0x11;
const EOP: u8 = 0x20;

// Interrupts off, stack at the end of RAM, watchdog off (it stays on after a watchdog
// reset, with its shortest delay). The reset cause goes to main as its argument.
global_asm!(
    ".section .boot,\"ax\",@progbits",
    ".global _start",
    "_start:",
    "cli",
    "clr r1",
    "wdr",
    "in r24, 0x34",
    "out 0x34, r1",
    "ldi r25, 0x18",
    "sts 0x60, r25",
    "sts 0x60, r1",
    "rcall stack",
    "rjmp main",
    ".global again",
    "again:",
    "clr r1",
    "rcall stack",
    "rjmp listen",
    "stack:",
    "pop r31",
    "pop r30",
    "ldi r28, 0xff",
    "ldi r29, 0x08",
    "out 0x3e, r29",
    "out 0x3d, r28",
    "ijmp",
    ".text",
);

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    loop {}
}

extern "C" {
    #[link_name = "again"]
    fn restart() -> !;
    #[link_name = "__program"]
    fn run_program() -> !; // address 0, see boot.ld
}

#[inline(always)]
fn again() -> ! {
    unsafe { restart() }
}

#[inline(always)]
fn get(a: u16) -> u8 {
    unsafe { read_volatile(a as *const u8) }
}

#[inline(always)]
fn put(a: u16, v: u8) {
    unsafe { write_volatile(a as *mut u8, v) }
}

#[inline(always)]
fn get16(a: u16) -> u16 {
    unsafe { read_volatile(a as *const u16) }
}

#[inline(always)]
fn put16(a: u16, v: u16) {
    unsafe { write_volatile(a as *mut u16, v) }
}

/// Timer 1, at 8 MHz. Its high byte is latched when the low byte is read.
#[inline(always)]
fn now() -> u16 {
    let t: u16;
    unsafe { asm!("lds {t:l}, 0x84", "lds {t:h}, 0x85", t = out(reg_pair) t, options(nostack)) };
    t
}

/// Runs f(0), f(1)... up to n - 1, or 256 times if n is 0. Smaller than a for loop.
#[inline(always)]
fn repeat(n: u8, mut f: impl FnMut(u8)) {
    let mut i = 0u8;
    loop {
        f(i);
        i = i.wrapping_add(1);
        if i == n {
            return;
        }
    }
}

#[inline(always)]
fn low() -> bool {
    get(get(LINK) as u16) & RX == 0
}

/// Counts the silence. True once it has lasted too long. Quick, as the loops that
/// wait for a signal must notice it within a small part of a bit.
#[inline(always)]
fn expired() -> bool {
    get(TIFR1) & 1 != 0 && tick()
}

/// Every 8.2 ms
#[inline(never)]
fn tick() -> bool {
    put(TIFR1, 1);
    put16(SILENCE, get16(SILENCE).wrapping_add(32));
    get(SILENCE + 1) >= get(LIMIT)
}

/// Waits until d cycles after t, and returns that moment.
#[inline(never)]
fn after(t: u16, d: u16) -> u16 {
    while now().wrapping_sub(t) < d {}
    t.wrapping_add(d)
}

#[inline(never)]
fn recv() -> u8 {
    let bit = get16(BIT);
    // the previous byte may still be in its last bit
    while low() {
        if expired() {
            again();
        }
    }
    while !low() {
        if expired() {
            again();
        }
    }
    let mut t = after(now(), bit / 2);
    let mut v = 0;
    repeat(8, |_| {
        t = after(t, bit);
        v >>= 1;
        if !low() {
            v |= 0x80;
        }
    });
    v
}

#[inline(never)]
fn send(v: u8) {
    let port = get(LINK) as u16 + 2;
    let bit = get16(BIT);
    let idle = get(port) | TX;
    let mut frame = (v as u16) << 1 | 0x200; // start, 8 bits, stop
    let mut t = now();
    while frame != 0 {
        put(port, if frame & 1 != 0 { idle } else { idle & !TX });
        frame >>= 1;
        t = after(t, bit);
    }
}

/// The end mark of a command, answered by INSYNC.
#[inline(never)]
fn end() {
    if recv() != EOP {
        again();
    }
    send(INSYNC);
}

/// Cycles from start until the input leaves this level.
#[inline(never)]
fn edge(start: u16, level: bool) -> u16 {
    while low() == level {
        if now().wrapping_sub(start) > 40000 {
            expired();
            again();
        }
    }
    now().wrapping_sub(start)
}

/// Reads two bytes that must be "0 ", and measures the speed from the first: its signal
/// is low for 5 bits, high for 2, low for 2, then high. The second byte starts one bit
/// later, so the checks come after it.
#[inline(always)]
fn measure() {
    let start = now();
    let five = edge(start, true);
    let seven = edge(start, false);
    let nine = edge(start, true);
    let bit = (nine as u32 * 7282 >> 16) as u16; // nine / 9
    put16(BIT, bit);
    let second = recv();
    two_bits(seven - five, bit);
    two_bits(nine - seven, bit);
    if second != EOP {
        again();
    }
}

/// Must last two bits, give or take half a bit.
#[inline(never)]
fn two_bits(x: u16, bit: u16) {
    if bit < 60 || x.wrapping_sub(bit + bit / 2) > bit {
        again();
    }
}

#[inline(always)]
fn flash(a: u16) -> u8 {
    let v: u8;
    unsafe { asm!("lpm {v}, Z", v = out(reg) v, in("Z") a, options(nostack, readonly)) };
    v
}

fn eeprom_ready() {
    while get(EECR) & 2 != 0 {}
}

/// One self-programming step. Waits for it to finish.
#[inline(never)]
fn spm(a: u16, word: u16, command: u8) {
    eeprom_ready();
    unsafe {
        asm!(
            "movw r0, {w}",
            "out 0x37, {c}",
            "spm",
            "clr r1",
            w = in(reg_pair) word, c = in(reg) command, in("Z") a,
            options(nostack)
        )
    };
    while get(SPMCSR) & 1 != 0 {}
}

#[inline(never)]
fn erase(a: u16) {
    spm(a, 0, 0x03);
    spm(a, 0, 0x11); // make the program area readable again
}

#[inline(never)]
fn write(a: u16, data: u16) {
    erase(a);
    repeat(PAGE / 2, |i| {
        let i = i as u16 * 2;
        spm(a + i, get16(data + i), 0x01);
    });
    spm(a, 0, 0x05);
    spm(a, 0, 0x11);
}

#[inline(never)]
fn eeprom_read(a: u16) -> u8 {
    eeprom_ready();
    put(EEARH, (a >> 8) as u8);
    put(EEARL, a as u8);
    put(EECR, 1);
    get(EEDR)
}

#[inline(always)]
fn eeprom_write(a: u16, v: u8) {
    if eeprom_read(a) != v {
        put(EEDR, v);
        unsafe { asm!("sbi 0x1f, 2", "sbi 0x1f, 1", options(nostack)) };
    }
}

/// Clock divider: 0 = 16 MHz, 1 = 8 MHz. The two writes must be within 4 cycles.
#[inline(always)]
fn speed(divider: u8) {
    unsafe {
        asm!("sts 0x61, {e}", "sts 0x61, {d}", e = in(reg) 0x80u8, d = in(reg) divider, options(nostack))
    };
}

/// Puts everything back as after a reset, then runs the program.
#[inline(never)]
fn start_program() -> ! {
    eeprom_ready();
    put(TCCR1B, 0);
    put(TCNT1H, 0);
    put(TCNT1L, 0);
    put(TIFR1, 1);
    put(PORTB, 0);
    put(DDRB, 0);
    put(PORTD, 0);
    put(DDRD, 0);
    speed(0);
    unsafe { run_program() }
}

/// A byte of the program as it will be once the update is finished.
#[inline(never)]
fn program(a: u16) -> u8 {
    if get(HELD) != 0 && a < PAGE as u16 {
        get(FIRST + a)
    } else {
        flash(a)
    }
}

/// Sends the CRC-32 of a page, as computed by zlib.
#[inline(never)]
fn send_checksum(a: u16) {
    let mut crc = !0u32;
    repeat(PAGE, |i| {
        crc ^= program(a + i as u16) as u32;
        repeat(8, |_| {
            let one = crc & 1 != 0;
            crc >>= 1;
            if one {
                crc ^= 0xEDB8_8320;
            }
        });
    });
    repeat(4, |_| {
        send(!crc as u8);
        crc >>= 8;
    });
}

#[inline(always)]
fn write_program(a: u16) -> u8 {
    if a >= BOOT || a as u8 & (PAGE - 1) != 0 {
        return FAILED;
    }
    if get(HELD) == 0 {
        repeat(PAGE, |i| put(FIRST + i as u16, flash(i as u16)));
        put(HELD, 1);
        erase(0);
    }
    if a == 0 {
        repeat(PAGE, |i| put(FIRST + i as u16, get(BUFFER + i as u16)));
    } else {
        write(a, BUFFER);
    }
    OK
}

#[inline(always)]
fn command() {
    put16(SILENCE, 0);
    let c = recv();
    let a = get16(ADDRESS);
    let mut result = OK;
    if c == 0x55 {
        let l = recv();
        let h = recv();
        end();
        put16(ADDRESS, u16::from_le_bytes([l, h]) << 1);
    } else if c == 0x64 || c == 0x74 {
        let h = recv();
        let l = recv();
        // 1 to 128 bytes to write, 1 to 256 to read
        if (h != 0) != (l == 0) {
            again();
        }
        let eeprom = recv() == b'E';
        if c == 0x74 {
            end();
            repeat(l, |i| {
                let a = a + i as u16;
                send(if eeprom { eeprom_read(a) } else { program(a) });
            });
        } else {
            if l > PAGE || h != 0 {
                again();
            }
            repeat(l, |i| put(BUFFER + i as u16, recv()));
            end();
            if eeprom {
                repeat(l, |i| eeprom_write(a + i as u16, get(BUFFER + i as u16)));
            } else {
                repeat(PAGE, |i| {
                    if i >= l {
                        put(BUFFER + i as u16, 0xFF);
                    }
                });
                result = write_program(a);
            }
        }
    } else if c == 0x43 {
        let pages = recv();
        end();
        repeat(pages, |i| send_checksum(a + i as u16 * PAGE as u16));
    } else {
        let mut skip = match c {
            0x42 => 20,
            0x45 => 5,
            0x56 => 4,
            0x41 => 1,
            _ => 0,
        };
        while skip != 0 {
            recv();
            skip -= 1;
        }
        end();
        if c == 0x56 {
            send(0);
        } else if c == 0x41 {
            send(3);
        } else if c == 0x75 {
            send(0x1E);
            send(0x95);
            send(0x0F);
        } else if c == 0x51 {
            if get(HELD) != 0 {
                write(0, FIRST);
            }
            send(OK);
            start_program();
        }
    }
    send(result);
}

#[no_mangle]
extern "C" fn main(reset_cause: u8) -> ! {
    speed(1);
    // Inputs pulled up: silent when nothing is connected
    put(PORTB, RX | TX | LED);
    put(DDRB, TX | LED);
    put(PORTD, RX | TX);
    put(DDRD, TX);
    put(TCCR1B, 1);
    put16(SILENCE, 0);
    put(HELD, 0);
    put(LIMIT, if reset_cause & 0x08 != 0 { LONG } else { SHORT });
    again()
}

/// Waits for "0 " on either link, then obeys commands. Entered through `again`.
#[no_mangle]
extern "C" fn listen() -> ! {
    put(LINK, PINB as u8);
    while !low() {
        put(LINK, (PINB + PIND) as u8 - get(LINK));
        if expired() {
            if flash(0) != 0xFF || flash(1) != 0xFF {
                start_program();
            }
            put16(SILENCE, 0);
        }
    }
    measure();
    put(LIMIT, LONG);
    send(INSYNC);
    send(OK);
    loop {
        command();
    }
}
