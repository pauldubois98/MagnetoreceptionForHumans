# Diagrams

- [`pcb_nano.svg`](pcb_nano.svg): the circuit of the compass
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
