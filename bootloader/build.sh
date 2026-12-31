#!/bin/sh
# Needs Rust nightly with rust-src, and avr-gcc and avr-objcopy in the PATH.
set -e
cd "$(dirname "$0")"
cargo +nightly build --release
avr-objcopy -O ihex target/avr-none/release/bootloader.elf bootloader.hex
avr-size -A target/avr-none/release/bootloader.elf
