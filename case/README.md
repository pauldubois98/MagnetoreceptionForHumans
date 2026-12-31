# Case

There are two versions: one to 3D print, and [one to laser-cut in wood](#laser-cut-version). Both use the sizes at the top of `case.py`. Each also exists for [the version with a bare ATmega328P](#version-with-a-bare-atmega328p).

## 3D-printed version

A 3D-printed box for the board and its battery, in three parts: a base, a snap-on lid and a belt clip. Closed, it measures 66 × 122 × 30 mm, plus the clip.

![The three parts, and the base with the board inside](preview.png)

### Before printing

The sizes were partly estimated from photos. Measure your own board and battery, and compare with the values at the top of `case.py`:

- the battery: 55 × 29 × 12 mm
- the tallest part above the board: 16 mm, in a space of 19 mm that leaves room for the plug of a USB cable
- the longest solder joint under the board: a bit over 4 mm, in a space of 5 mm
- the position of the two USB sockets
- the slide switch: 19.7 mm from ear to ear, with ears 4.8 mm wide and a body 10.6 mm long
- the thickness of the belt: 5 mm

The Bluetooth switch slides into the holder above the battery, with its lever through the slot in the wall. The lid holds it in place. It only switches the Bluetooth module off: to switch everything off, open the lid and unplug the battery.

To change a size, edit `case.py`, then make the parts again. You need [uv](https://docs.astral.sh/uv/). From the project folder:

```sh
uv run --group case case/case.py
```

### Printing

`base.stl`, `lid.stl` and `clip.stl` are already turned the right way for printing. The clip lies on its side, so that the layers run along the spring and it does not snap.

The four pegs of the clip go into the square holes under the base.

## Laser-cut version

A box with finger joints, a lid that slides under four hooks, and a loop for the belt. It is glued, except for the lid: there are no steel screws, because they would disturb the compass.

![The box, and the parts to cut](laser_preview.png)

`laser_2.5mm.svg` and `laser_3.75mm.svg` are ready to cut, at their real size in mm. For another thickness, from 2 to 4.4 mm, measure the wood and run, from the project folder:

```sh
uv run --group case case/laser.py --thickness 3
```

- `--kerf 0.15` is the width that the laser burns away. Increase it if the joints are loose, reduce it if they are too tight.
- `--sheet 300` is the width of the sheet.

### Cutting

Cut the red lines (holes) before the blue ones (outlines). Try the joints first with small parts: cut only the divider and the two lips, which fit into each other.

### Assembly

1. Glue the two ribs and the divider into the floor, with the taller ends of the ribs on the side away from the USB openings.
2. Glue the two lips into the divider, with their hooks above the ribs, and the two stops into the sensor end.
3. Glue the four walls around the floor.
4. Glue the post under the lid. Leave the two keys loose.
5. Stack the belt spacers into two equal piles, glue them under the floor, then glue the bridge on top.
6. Push the switch into its slot from the inside, and hold it with glue or two M2 screws in nylon or brass.
7. Slide the top of the board under the lips, then lower the other end.

To close the box, put the lid on 6.5 mm towards the sensor end, slide it under the hooks, and push the two keys into the gaps that remain by the hooks at the battery end.

## Version with a bare ATmega328P

These cases are for the [board with a bare ATmega328P](../diagrams/README.md#version-with-a-bare-atmega328p). **That board has not been built yet**: the cases follow its drawing, and the heights are estimates. Build the board first, then measure it and compare with the top of `case_atmega328p.py`.

| | Files | Closed size |
|---|---|---|
| 3D-printed | `atmega328p_base.stl`, `atmega328p_lid.stl` and the same `clip.stl` | 66 × 117 × 27 mm, plus the clip |
| Laser-cut, 2.5 mm | `atmega328p_laser_2.5mm.svg` | 67 × 122 × 32 mm, plus the belt loop |
| Laser-cut, 3.75 mm | `atmega328p_laser_3.75mm.svg` | 70 × 126 × 34 mm, plus the belt loop |

![The printed case, and the parts inside](atmega328p_preview.png)

![The wooden case, and the parts to cut](atmega328p_laser_preview.png)

They are printed, cut and assembled like the others, with these differences:

- There is one USB opening, for the charger.
- There are two switches. The power switch goes in the left wall, above the battery, and the Bluetooth switch in the right wall. Cover their pins with tape or heat-shrink tube.
- The motor is glued to the floor beside the board, next to the Bluetooth module, as far as possible from the sensor. The room for it is 21 × 10 mm, and 10 mm high. If its weight spins in the open, check that it touches nothing.
- The wires of the battery and of the power switch pass through the gap in the divider, then under the Bluetooth module.

To make the parts again after changing a size:

```sh
uv run --group case case/case_atmega328p.py
uv run --group case case/laser.py --board atmega328p --thickness 2.5
```
