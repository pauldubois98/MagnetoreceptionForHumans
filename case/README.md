# Case

A 3D-printed box for the board and its battery, in three parts: a base, a snap-on lid and a belt clip. Closed, it measures 66 × 120 × 29 mm, plus the clip.

![The three parts, and the base with the board inside](preview.png)

## Before printing

The sizes were partly estimated from a photo. Measure your own board and battery, and compare with the values at the top of `case.py`:

- the battery: 60 × 30 × 11 mm
- the tallest part above the board: 18.5 mm, plus 1 mm of room
- the position of the two USB sockets
- the thickness of the belt: 5 mm

There is no opening for the Bluetooth switch: open the lid to use it.

To change a size, edit `case.py`, then make the parts again. You need [uv](https://docs.astral.sh/uv/). From the project folder:

```sh
uv run --group case case/case.py
```

## Printing

`base.stl`, `lid.stl` and `clip.stl` are already turned the right way for printing. The clip lies on its side, so that the layers run along the spring and it does not snap.

The four pegs of the clip go into the square holes under the base.
