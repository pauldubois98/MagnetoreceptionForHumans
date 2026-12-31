# Magnetoreception for humans

Some birds can sense the Earth's magnetic field. This project gives people a simple version of that sense: a small box, clipped to the back of a belt, that vibrates when its wearer faces north or south.

The box contains an Arduino Nano, a magnetic field sensor (GY-271), a vibration motor, a Bluetooth module and a battery. The length and strength of the vibrations, the moment they come and the way the box is worn can all be changed over Bluetooth.

To see what the compass measures and change its settings, open the [compass page](https://pauldubois98.github.io/MagnetoreceptionForHumans/) in Chrome, on a phone or a computer. [More about the page](app/README.md).

## Battery life

| Bluetooth | Typical current | Time between charges |
|---|---|---|
| Switched off | 15–25 mA | 40–65 hours |
| On and connected | 25–45 mA | 22–40 hours |
| On, nothing connected | 45–65 mA | 15–22 hours |

Bluetooth uses the most when nothing is connected, because the module keeps announcing itself.

The battery life changes in proportion to its capacity. [Consumption of each part](diagrams/nano/README.md#battery-consumption).
