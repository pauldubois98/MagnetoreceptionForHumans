# Magnetoreception for humans

Some birds can sense the Earth's magnetic field. This project gives people a simple version of that sense: a small box, clipped to the back of a belt, that vibrates when its wearer faces north or south.

The box contains an Arduino Nano, a magnetic field sensor (GY-271), a vibration motor, a Bluetooth module and a battery. The length and strength of the vibrations, the moment they come and the way the box is worn can all be changed over Bluetooth.

To see what the compass measures and change its settings, open the [compass page](https://pauldubois98.github.io/MagnetoreceptionForHumans/) in Chrome, on a phone or a computer. [More about the page](app/README.md).

## Battery life

Estimated for a 3.7 V, 1200 mAh lithium battery, of which about 1000 mAh is usable. These figures come from the typical consumption of the parts, not from a measurement.

| Bluetooth | Typical current | Time between charges |
|---|---|---|
| Switched off | 15–25 mA | 40–65 hours |
| On and connected | 25–45 mA | 22–40 hours |
| On, nothing connected | 45–65 mA | 15–22 hours |

Bluetooth uses the most when nothing is connected, because the module keeps announcing itself. It is only needed to change the settings or update the program, so switch it off the rest of the time: the compass works without it.

The vibrations hardly count: even at 100 an hour, they add less than 1 mA on average. For another battery, the time changes in proportion to its capacity. [Consumption of each part](diagrams/README.md#battery-consumption).
