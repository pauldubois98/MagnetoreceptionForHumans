# Case

A 3D-printed box for the board and its battery, in three parts: a base, a snap-on lid and a belt clip. Closed, it measures 66 × 122 × 30 mm, plus the clip.

![The three parts, and the base with the board inside](preview.png)

## Before printing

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

## Printing

`base.stl`, `lid.stl` and `clip.stl` are already turned the right way for printing. The clip lies on its side, so that the layers run along the spring and it does not snap.

The four pegs of the clip go into the square holes under the base.
