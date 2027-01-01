# Case for the ATmega328P version

These cases are for the [board with a bare ATmega328P](../../diagrams/atmega328p/README.md). **They have not been made yet.** Their sizes were estimated from photos of the first board, where the sensor and the battery plug are not exactly where the drawing puts them. Before printing or cutting, measure your parts and compare with the top of [`atmega328p.py`](../scripts/atmega328p.py):

- from the top of the board to the top of the Bluetooth module in its socket: 16 mm at most, in a space of 17 mm
- the motor with its rubber sleeve: 10 × 5 × 5 mm. This sets the size of its cradles.
- the battery: 55 × 29 × 12 mm
- from the left edge of the board to the sensor: at least 5 mm, for the post under the wooden lid

| | Files | Closed size |
|---|---|---|
| 3D-printed | `base.stl`, `lid.stl` and the same [`clip.stl`](../clip.stl) | 66 × 110 × 28 mm, plus the clip |
| Laser-cut, 2.5 mm | `laser_2.5mm.svg` | 67 × 114 × 33 mm, plus the belt loop |
| Laser-cut, 3.75 mm | `laser_3.75mm.svg` | 70 × 117 × 35 mm, plus the belt loop |

![The printed case, and the parts inside](preview.png)

![The wooden case, and the parts to cut](laser_preview.png)

The printed case is made like [the one for the Nano](../nano/README.md#3d-printed-version). To build the wooden one, follow the [step-by-step tutorial](../laser_tutorial/README.md). Both differ from the Nano cases in a few ways:

- There is one USB opening, for the charger.
- The Bluetooth switch goes in the right wall. Cover its pins with tape or heat-shrink tube. There is no power switch: to turn everything off, unplug the battery.
- **The motor has its own place**, beside the board and far from the sensor: it lies in the notches of two cradles. Hold it with a little hot glue or double-sided tape, so that it shakes the box. Its weight must stick out past the cradles, on the side away from the battery, and touch nothing.
- The sensor is on the board, so the box ends just after it. The wooden case has no stops to glue: its end wall holds the board, and one of the two ribs is glued against that wall.
- The wires of the battery pass through the gap in the divider, then under the Bluetooth module.

To make the parts again after changing a size:

```sh
uv run --group case case/scripts/atmega328p.py
uv run --group case case/scripts/laser.py --board atmega328p --thickness 2.5
```
