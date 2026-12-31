# Diagrams

- [`pcb_nano.svg`](pcb_nano.svg): the circuit of the compass
- [`pcb_atmega328p.svg`](pcb_atmega328p.svg) and [`board_atmega328p.svg`](board_atmega328p.svg): a second version with a bare ATmega328P, which uses less battery, and [how to arrange it on a board](#version-with-a-bare-atmega328p)
- [`pcb_xiao_nrf52840.svg`](pcb_xiao_nrf52840.svg): the circuit of a [much smaller version with a XIAO nRF52840](#small-version-with-a-xiao-nrf52840)
- [`wiring_xiao_case.svg`](wiring_xiao_case.svg): the places and wires of this small version [in its 3D-printed case, without a board](#in-the-case-without-a-board)
- [`wiring_uno_programs_nano.svg`](wiring_uno_programs_nano.svg): how to wire an Arduino Uno to install the [bootloader](../bootloader/README.md) on the Nano

## Battery consumption

These are typical values for each part of the compass circuit, not measurements. They may differ from one module to another.

| Part | Typical current |
|---|---|
| Arduino Nano at 8 MHz, with its power LED and USB chip | 15–25 mA |
| Bluetooth module, connected | 10–20 mA |
| Bluetooth module, nothing connected | 30–40 mA |
| Bluetooth module, switched off | 0 mA |
| Resistors between D9 and the Bluetooth module | 1.3 mA, only while D9 is on |
| GY-271 compass sensor | less than 1 mA |
| Vibration motor | about 80 mA while it buzzes, less than 1 mA on average |

- **Motor:** the average is for 100 buzzes an hour, of 0.3 s each at full strength.
- **D9:** the program switches this pin off after 2 minutes without a Bluetooth command. It comes back on with the next command.
- **Power LED of the Nano:** it uses a few mA all the time. Removing it, or its resistor, saves a little.

The Nano and the Bluetooth module use nearly everything, so the totals only count these two. The times are for a 1200 mAh battery, of which about 1000 mAh is usable:

| Bluetooth | Nano + Bluetooth module | Total | Time between charges |
|---|---|---|---|
| Switched off | 15–25 + 0 mA | 15–25 mA | 40–65 hours |
| On and connected | 15–25 + 10–20 mA | 25–45 mA | 22–40 hours |
| On, nothing connected | 15–25 + 30–40 mA | 45–65 mA | 15–22 hours |

When the battery runs low, Bluetooth will probably stop first: these modules are usually specified for at least 3.6 V.

### Measuring it

Put a multimeter, in mA mode, in series with the + wire of the battery. For the 1200 mAh battery, divide 1000 by the reading to get the hours: 40 mA gives 25 hours.

## Version with a bare ATmega328P

**This version has not been built yet.** The connections were checked by a script against the circuit, but try it on a breadboard before soldering.

The chip alone uses about 4–5 mA, instead of 15–25 mA for a Nano. With a 1200 mAh battery, the estimates become:

| Bluetooth | Time between charges |
|---|---|
| Switched off | 140–200 hours |
| On and connected | 35–65 hours |
| On, nothing connected | 20–30 hours |

There is no USB port for programs: they arrive over Bluetooth, or from an Arduino Uno with the chip out of its socket.

### Arrangement

![Parts and wires on a 5 × 7 cm board](board_atmega328p.svg)

- **The sensor is at one end**, past the edge of the board. The motor and the battery, which disturb it most, go at the other end. The charger, with its steel USB socket, is about 4 cm from the sensor chip.
- **The chip is turned so that its pins face what they connect to:** SDA and SCL are on the sensor side, D8 and D9 on the Bluetooth side.
- **Most connections are short bare wires**, or solder between neighbouring holes, on the copper side. They never cross. Only one insulated wire is needed on the board, plus those of the two switches and the motor.
- The charger's pads do not fall exactly on the holes: bend the legs a little.
- Instead of the resonator, a 16 MHz crystal in K17 and M17 also works, with a 22 pF capacitor from each of these holes to L17 (GND).

### Wires on the copper side

Each line is one piece of bare wire, bent at the holes in the middle.

| Connection | Holes |
|---|---|
| Charger OUT+, to the power switch | H10 – H11 |
| Battery + | J10 – J5 – Q5 |
| Battery − | L10 – L6 – Q6 |
| +BAT | I11 – O11 – O9 |
| +BAT | M11 – M14 – X14 |
| +BAT | O14 – O17 |
| +BAT | O16 – P16 |
| GND | N10 – N8 – P8 – P12 – O12 – O13 – X13 |
| GND | D16 – D18 – W18 – W15 |
| GND | C17 – D17 |
| GND | N15 – N18 |
| GND | L17 – L18 |
| D9 to R1 | H12 – G12 |
| R1 to Bluetooth RXD and R2 | B12 – B17 |
| Bluetooth TXD to D8 | C16 – C15 – H15 |
| Bluetooth switch to Bluetooth VCC | E16 – E17 |
| SDA | T12 – T11 – X11 |
| SCL | U12 – X12 |
| XTAL1 | M15 – M17 |
| XTAL2 | L15 – L16 – K16 – K17 |
| D3 to R3 | Q15 – Q17 – P17 |
| R3 to the base of Q1 | S17 – T17 |
| D1, collector of Q1 and motor | S16 – U16 |
| RST to R4 | U15 – V15 |

On the other side, one **insulated** wire carries GND from W13 to W15.

Before fitting the charger, the chip and the other modules, check with a multimeter that +BAT and GND are not connected (I11 and N10), and neither are B− and GND (Q6 and N10).

### Installing the program

A new chip needs the bootloader and the program once. This also works without the resonator, on a breadboard. It takes an Arduino Uno with the *ArduinoISP* example, and avrdude 7 or later.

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

After this, the chip only runs with its resonator. Later updates go through the [compass page](https://pauldubois98.github.io/MagnetoreceptionForHumans/), which also loads the settings exported from another board. Calibrate, then set the direction of the box again.

## Small version with a XIAO nRF52840

**This version has not been built, and its program does not exist yet.** It should measure 61 × 41 × 20 mm, about a fifth of the volume of the current box, plus the clip.

The [Seeed XIAO nRF52840](https://wiki.seeedstudio.com/XIAO_BLE/) replaces the Nano, the Bluetooth module and the charger. The sensor stays the same.

### Parts

- Seeed XIAO nRF52840. The Sense version also fits, but its extras are not used; the Plus version has its battery pads elsewhere.
- GY-271 compass sensor
- 3 V vibration motor, 100 mA at most
- 3.7 V lithium battery **with its own protection circuit**: the XIAO has none
- PN2222A transistor, 1N4148 diode, 1 kΩ resistor, ceramic capacitor of 10 to 22 µF
- optionally, a small switch on the + wire of the battery. The case has no opening for it.

### In the case, without a board

![Places, wires, motor circuit and levels](wiring_xiao_case.svg)

The [case](../case/README.md#small-version-with-a-xiao-nrf52840) has a place for each part. Thin, flexible, insulated wires join them.

- **Battery:** EEMB 603449, 1100 mAh, 51 × 34.5 × 6.3 mm. It lies on a tray above the electronics.
- **Motor:** a flat coin motor, 10 × 2.7 mm, on a separate holder.
- **The sensor and the motor are at opposite ends**, about 5 cm apart.
- **Bluetooth range:** the battery covers the antenna, which weakens the signal. Try the connection before gluing anything.

To use another motor, print another holder and check its current:

| Motor current | Change in the circuit |
|---|---|
| up to 100 mA | none |
| 100 to 200 mA | the red wire of the motor and the stripe of D1 go to BAT+ instead of 3V3, and R1 becomes 470 Ω |
| more | Q1 also has to be replaced, by a MOSFET that works at 3 V |

On BAT+, the motor gets up to 4.2 V: for a 3 V motor, limit its strength in the program.

### Battery and charging

- **Between charges:** very roughly 180 to 440 hours with Bluetooth always on, if the whole circuit uses 2 to 5 mA. This depends on the program and has to be measured.
- **Charging:** over USB-C, at 100 mA if the program sets P0.13 low, otherwise 50 mA. That is about 13 or 26 hours for 1100 mAh.

### For the program

- Sensor on SDA = D6 and SCL = D5. These are not the usual pins of the XIAO: they are the closest to the sensor.
- Motor on D8, set to high drive: a normal output is too weak for the transistor.
- Bluetooth is Low Energy only, so the [compass page](https://pauldubois98.github.io/MagnetoreceptionForHumans/) needs a new connection with Web Bluetooth.
