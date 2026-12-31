# Case for the XIAO nRF52840 version

**This case has not been printed yet.** A script checked that the parts do not overlap, using approximate sizes for the electronics.

It is for the [version without a circuit board](../../diagrams/xiao/README.md#in-the-case-without-a-board): each part has its own place, with wires between them. Closed, it measures 61 × 41 × 20 mm, plus the clip.

![The parts of the case, empty and with the electronics](preview.png)

Print `base.stl`, `motor_holder.stl`, `tray.stl`, `lid.stl`, and the same [`clip.stl`](../clip.stl) as for the larger cases. They are already turned the right way. PETG is better than PLA for the lid, because its tabs bend.

## Before printing

Measure your parts and compare them with the values at the top of [`xiao.py`](../scripts/xiao.py):

- the battery: 51 × 34.5 × 6.3 mm
- the sensor's board: 14.5 × 13.5 × 1.6 mm, without its row of pins
- the motor: 10 × 2.7 mm

Then, from the project folder:

```sh
uv run --group case case/scripts/xiao.py
```

## Another motor

The motor sits on its own holder. Change `MOTOR` in `xiao.py`, run the command above, and print only `motor_holder.stl` again. It accepts:

- a coin motor, up to 10.6 mm wide and 6.8 mm thick
- a cylinder with a turning weight, up to 7 mm wide and 25 mm long in all. The weight turns freely at one end.

Some motors also need [a change in the circuit](../../diagrams/xiao/README.md#in-the-case-without-a-board).

## Assembly

1. Glue the pegs of the clip into the square holes under the base.
2. Solder the wires, then put the XIAO in: its USB socket first, tilted, then the other end.
3. Put in the sensor and the motor holder, each with a drop of glue.
4. Pass the battery wires through the notch of the tray. Lay the tray down with its feet on the XIAO and the sensor.
5. Lay the battery on the tray, against the sensor end, then press the lid on.

To open it, use the notch at the sensor end.
