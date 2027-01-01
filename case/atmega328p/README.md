# Case for the ATmega328P version

These cases are for the [board with a bare ATmega328P](../../diagrams/atmega328p/README.md). **That board has not been built yet**: the cases follow its drawing, and the heights are estimates. Build the board first, then measure it and compare with the top of [`atmega328p.py`](../scripts/atmega328p.py).

| | Files | Closed size |
|---|---|---|
| 3D-printed | `base.stl`, `lid.stl` and the same [`clip.stl`](../clip.stl) | 66 × 110 × 27 mm, plus the clip |
| Laser-cut, 2.5 mm | `laser_2.5mm.svg` | 67 × 114 × 32 mm, plus the belt loop |
| Laser-cut, 3.75 mm | `laser_3.75mm.svg` | 70 × 117 × 34 mm, plus the belt loop |

![The printed case, and the parts inside](preview.png)

![The wooden case, and the parts to cut](laser_preview.png)

The printed case is made like [the one for the Nano](../nano/README.md#3d-printed-version). To build the wooden one, follow the [step-by-step tutorial](../laser_tutorial/README.md). Both differ from the Nano cases in a few ways:

- There is one USB opening, for the charger.
- There are two switches. The power switch goes in the left wall, above the battery, and the Bluetooth switch in the right wall. Cover their pins with tape or heat-shrink tube.
- The motor is glued to the floor beside the board, next to the Bluetooth module, as far as possible from the sensor. The room for it is 21 × 10 mm, and 10 mm high. If its weight spins in the open, check that it touches nothing.
- The sensor is on the board, so the box ends just after it. The wooden case has no stops to glue: its end wall holds the board, and one of the two ribs is glued against that wall.
- The wires of the battery and of the power switch pass through the gap in the divider, then under the Bluetooth module.

To make the parts again after changing a size:

```sh
uv run --group case case/scripts/atmega328p.py
uv run --group case case/scripts/laser.py --board atmega328p --thickness 2.5
```
