# Case

Each version of the compass has its own folder:

| Folder | Version | Closed size | Made by |
|---|---|---|---|
| [`nano`](nano/README.md) | the current board, with an Arduino Nano | 66 × 122 × 30 mm | 3D printing or laser cutting |
| [`atmega328p`](atmega328p/README.md) | a bare ATmega328P, not built yet | 66 × 110 × 27 mm | 3D printing or laser cutting |
| [`xiao`](xiao/README.md) | a XIAO nRF52840, much smaller, not built yet | 61 × 41 × 20 mm | 3D printing |

The sizes are those of the printed cases, without the clip. The same belt clip, [`clip.stl`](clip.stl), fits the three printed cases.

To build a wooden case, follow the [step-by-step tutorial](laser_tutorial/README.md).

The [`scripts`](scripts) folder makes all these files. To change a size, edit the values at the top of the script of your version, then run it from the project folder. You need [uv](https://docs.astral.sh/uv/).

```sh
uv run --group case case/scripts/nano.py
uv run --group case case/scripts/atmega328p.py
uv run --group case case/scripts/xiao.py
uv run --group case case/scripts/laser.py --board nano
```

`nano.py` also makes the clip.
