# ATmega328P version

A compass with a bare ATmega328P instead of the Nano: see its [circuit](circuit.svg) and its [case](../../case/atmega328p/README.md).

**This version has not been built yet.** The connections were checked by a script against the circuit, but try it on a breadboard before soldering.

The chip alone uses about 4–5 mA, instead of 15–25 mA for a Nano. With a 1200 mAh battery, the estimates become:

| Bluetooth | Time between charges |
|---|---|
| Switched off | 140–200 hours |
| On and connected | 35–65 hours |
| On, nothing connected | 20–30 hours |

There is no USB port for programs: they arrive over Bluetooth, or from an Arduino Uno with the chip out of its socket.

## Arrangement

![Parts and wires on a 5 × 7 cm board](board.svg)

- **Every part is on the board, and the sensor is at one end**, flat beside the chip. The motor and the battery, which disturb it most, go at the other end. The charger's steel USB socket is about 2.5 cm from the sensor chip: calibrate with everything in its final place.
- **The sensor is turned a quarter turn**, so that its pins face the chip and its four wires are short and straight.
- **The chip is turned so that its pins face what they connect to:** SDA and SCL are on the sensor side, D8 and D9 on the Bluetooth side.
- **Most connections are short bare wires**, or solder between neighbouring holes, on the copper side. They never cross. Only one insulated wire is needed on the board, plus those of the two switches and the motor.
- The charger's pads do not fall exactly on the holes: bend the legs a little.
- **Y1 is a 16 MHz crystal with two legs**, in I17 and K17, either way round. It needs two 22 pF ceramic capacitors: C4 from M17 to M18, and C5 from G17 to G18. The program slows the chip to 8 MHz, which suits the battery voltage: do not use an 8 MHz crystal.

## Wires on the copper side

Each line is one piece of bare wire, bent at the holes in the middle.

| Connection | Holes |
|---|---|
| Charger OUT+, to the power switch | H10 – H11 |
| Battery + | J10 – J5 – Q5 |
| Battery − | L10 – L6 – Q6 |
| +BAT | I11 – O11 – O9 |
| +BAT | M11 – M14 – W14 – W10 |
| +BAT | O14 – O17 |
| +BAT | O16 – P16 |
| GND | N10 – N8 – P8 – P12 – O12 – O13 – V13 – V10 |
| GND | D16 – D18 – X18 – X13 |
| GND | C17 – D17 |
| GND | N15 – N18 |
| D9 to R1 | H12 – G12 |
| R1 to Bluetooth RXD and R2 | B12 – B17 |
| Bluetooth TXD to D8 | C16 – C15 – H15 |
| Bluetooth switch to Bluetooth VCC | E16 – E17 |
| SDA | T12 – T10 |
| SCL | U12 – U10 |
| XTAL1, to the crystal and C4 | M15 – M17 – K17 |
| XTAL2, to the crystal and C5 | L15 – L16 – I16 – I17 – G17 |
| D3 to R3 | Q15 – Q17 – P17 |
| R3 to the base of Q1 | S17 – T17 |
| D1, collector of Q1 and motor | S16 – U16 |
| RST to R4 | U15 – V15 |

On the other side, one **insulated** wire carries GND from V13 to X13.

Before fitting the charger, the chip and the other modules, check with a multimeter that +BAT and GND are not connected (I11 and N10), and neither are B− and GND (Q6 and N10).

## Installing the program

A new chip needs the bootloader and the program once. This also works without the crystal, on a breadboard. It takes an Arduino Uno with the *ArduinoISP* example, and avrdude 7 or later.

| Uno | ATmega328P |
|---|---|
| 10 | pin 1 (RST) |
| 11 | pin 17 (D11) |
| 12 | pin 18 (D12) |
| 13 | pin 19 (D13) |
| 5V | pins 7 and 20 |
| GND | pins 8 and 22 |

From the project folder, with the port of the Uno instead of `/dev/ttyACM0`. **This erases the chip.**

```sh
avrdude -p atmega328p -c arduino_as_isp -P /dev/ttyACM0 -b 19200 -e \
  -U flash:w:bootloader/bootloader.hex:i -U flash:w:docs/firmware_nano.hex:i \
  -U lock:w:0xEF:m -U efuse:w:0xFD:m -U hfuse:w:0xDA:m -U lfuse:w:0xFF:m
```

After this, the chip only runs with its crystal and the two 22 pF capacitors. Later updates go through the [compass page](https://pauldubois98.github.io/MagnetoreceptionForHumans/), which also loads the settings exported from another board. Calibrate, then set the direction of the box again.
