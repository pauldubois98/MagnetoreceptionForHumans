# Case for the Nano version

There are two cases for the [board with an Arduino Nano](../../diagrams/nano/README.md): one to 3D print, and [one to laser-cut in wood](#laser-cut-version). Both use the sizes at the top of [`nano.py`](../scripts/nano.py).

## 3D-printed version

A 3D-printed box for the board and its battery, in three parts: a base, a snap-on lid and a belt clip. Closed, it measures 66 × 122 × 30 mm, plus the clip.

![The three parts, and the base with the board inside](preview.png)

### Before printing

The sizes were partly estimated from photos. Measure your own board and battery, and compare with the values at the top of `nano.py`:

- the battery: 55 × 29 × 12 mm
- the tallest part above the board: 16 mm, in a space of 19 mm that leaves room for the plug of a USB cable
- the longest solder joint under the board: a bit over 4 mm, in a space of 5 mm
- the position of the two USB sockets
- the slide switch: 19.7 mm from ear to ear, with ears 4.8 mm wide and a body 10.6 mm long
- the thickness of the belt: 5 mm

The Bluetooth switch slides into the holder above the battery, with its lever through the slot in the wall. The lid holds it in place. It only switches the Bluetooth module off: to switch everything off, open the lid and unplug the battery.

To change a size, edit `nano.py`, then make the parts again. You need [uv](https://docs.astral.sh/uv/). From the project folder:

```sh
uv run --group case case/scripts/nano.py
```

### Printing

`base.stl`, `lid.stl` and [`clip.stl`](../clip.stl) are already turned the right way for printing. The clip lies on its side, so that the layers run along the spring and it does not snap.

The four pegs of the clip go into the square holes under the base.

## Laser-cut version

A box with finger joints, a lid that slides under four hooks, and a loop for the belt. It is glued, except for the lid: there are no steel screws, because they would disturb the compass.

![The box, and the parts to cut](laser_preview.png)

`laser_2.5mm.svg` and `laser_3.75mm.svg` are ready to cut, at their real size in mm. For another thickness, from 2 to 4.4 mm, measure the wood and run, from the project folder:

```sh
uv run --group case case/scripts/laser.py --thickness 3
```

- `--kerf 0.15` is the width that the laser burns away. Increase it if the joints are loose, reduce it if they are too tight.
- `--sheet 300` is the width of the sheet.

To cut and build it, follow the [step-by-step tutorial](../laser_tutorial/README.md).
