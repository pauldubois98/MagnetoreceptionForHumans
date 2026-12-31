# XIAO nRF52840 version

A much smaller compass: see its [circuit](circuit.svg) and its [case](../../case/xiao/README.md).

**This version has not been built, and its program does not exist yet.** It should measure 61 × 41 × 20 mm, about a fifth of the volume of the current box, plus the clip.

The [Seeed XIAO nRF52840](https://wiki.seeedstudio.com/XIAO_BLE/) replaces the Nano, the Bluetooth module and the charger. The sensor stays the same.

## Parts

- Seeed XIAO nRF52840. The Sense version also fits, but its extras are not used; the Plus version has its battery pads elsewhere.
- GY-271 compass sensor
- 3 V vibration motor, 100 mA at most
- 3.7 V lithium battery **with its own protection circuit**: the XIAO has none
- PN2222A transistor, 1N4148 diode, 1 kΩ resistor, ceramic capacitor of 10 to 22 µF
- optionally, a small switch on the + wire of the battery. The case has no opening for it.

## In the case, without a board

![Places, wires, motor circuit and levels](wiring.svg)

The [case](../../case/xiao/README.md) has a place for each part. Thin, flexible, insulated wires join them.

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

## Battery and charging

- **Between charges:** very roughly 180 to 440 hours with Bluetooth always on, if the whole circuit uses 2 to 5 mA. This depends on the program and has to be measured.
- **Charging:** over USB-C, at 100 mA if the program sets P0.13 low, otherwise 50 mA. That is about 13 or 26 hours for 1100 mAh.

## For the program

- Sensor on SDA = D6 and SCL = D5. These are not the usual pins of the XIAO: they are the closest to the sensor.
- Motor on D8, set to high drive: a normal output is too weak for the transistor.
- Bluetooth is Low Energy only, so the [compass page](https://pauldubois98.github.io/MagnetoreceptionForHumans/) needs a new connection with Web Bluetooth.
