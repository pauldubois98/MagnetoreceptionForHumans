# Bootloader

Lets the Arduino Nano receive a new program over Bluetooth, as well as over USB. It is written in Rust and fits in the 2 KB reserved for a bootloader (1,928 bytes).

If an update is interrupted, it can always be started again: the board waits for a complete program before running anything. The comments at the top of [src/main.rs](src/main.rs) explain how it works.

## Install

This is needed once per board. It takes an Arduino Uno and avrdude 7 or later.

1. Load the *ArduinoISP* example on the Uno (Arduino IDE: File > Examples > ArduinoISP).
2. Wire the Uno to the Nano as in [this diagram](../diagrams/wiring_uno_programs_nano.svg).
3. Write the bootloader. **This erases the program and the settings on the Nano.** Replace `/dev/ttyACM0` with the port of the Uno.

   ```sh
   avrdude -p atmega328p -c arduino_as_isp -P /dev/ttyACM0 -b 19200 -e -U flash:w:bootloader.hex:i
   ```

4. Set the fuses, then the lock byte that keeps programs from overwriting the bootloader.

   ```sh
   avrdude -p atmega328p -c arduino_as_isp -P /dev/ttyACM0 -b 19200 -D \
     -U lfuse:w:0xFF:m -U hfuse:w:0xDA:m -U efuse:w:0xFD:m -U lock:w:0xEF:m
   ```

The Nano now waits for a program. The first one can be sent over its own USB port with `avrdude -c arduino -b 57600`.

## Build

`bootloader.hex` is ready to use. To build it again, install Rust nightly with the `rust-src` component and the AVR GCC tools, then run:

```sh
./build.sh
```

The file here was built with rustc 1.103.0-nightly (2026-12-29). Another version may give a different size, which must stay under 2,048 bytes.
