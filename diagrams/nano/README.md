# Nano version

The current compass, with an Arduino Nano. Its [cases](../../case/nano/README.md) can be 3D-printed or laser-cut.

![Circuit of the compass](circuit.svg)

[`uno_programmer.svg`](uno_programmer.svg) shows how to wire an Arduino Uno to install the [bootloader](../../bootloader/README.md) on the Nano.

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
