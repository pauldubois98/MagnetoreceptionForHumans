#!/usr/bin/env python3
"""Laser-cut wooden case for the compass board. All sizes are in mm.
Run: uv run --group case case/scripts/laser.py [--board atmega328p] [--thickness 2.5] [--kerf 0.15] [--sheet 300]
Writes laser_<thickness>mm.svg in the folder of that version: case/nano or case/atmega328p.
Without --thickness, it makes them for 2.5 and 3.75 mm.

The sizes of the board, battery and switch are those at the top of nano.py and atmega328p.py,
and so are the directions: x goes right from the board's left edge (USB side), y goes down from its
top edge.
"""

import argparse
import itertools
from pathlib import Path

from manifold3d import CrossSection, JoinType, Manifold, OpType

import atmega328p
import nano
from nano import BATTERY, BELT, BOARD_L, BOARD_T, BOARD_W, GAP_L, SWITCH, UNDER

BOARDS = {"nano": nano, "atmega328p": atmega328p}
SWITCH_HOLES = (15, 2.4)  # distance between the holes in the switch's ears, and their diameter
SLIDE = 6.5  # how far the lid slides under its hooks
NECK, HOOK, HOOK_T = 8, 5, 4  # hooks: width at the lid, reach over the lid, height above it
LOOP = (62, 30, 44)  # belt loop: length, width, widest belt
LOOSE = 0.2  # gap around the parts that move
MARGIN = 3  # between the parts on the sheet


def rect(x0, x1, y0, y1):
    return CrossSection.square((x1 - x0, y1 - y0)).translate((x0, y0))


def fingers(start, end, size=9):
    """The fingers of the first part along an edge; the second part has the gaps and both ends."""
    n = max(3, round((end - start) / size) // 2 * 2 + 1)
    step = (end - start) / n
    return [(start + i * step, start + (i + 1) * step) for i in range(1, n, 2)]


def parts(t, layout=nano):
    """name: (shape, plane, position, copies). The plane and position say where it goes in the box."""
    x0, x1 = -GAP_L, -GAP_L + max(BATTERY[0] + 5, BOARD_W + GAP_L + layout.SIDE)
    y1 = BOARD_L + (layout.GAP_BOTTOM if layout.STOPS else 0.5)
    yb = -max(layout.GAP_TOP, 4.5) - t  # the lips need this room; battery side of the divider
    y0 = yb - (BATTERY[1] + 2)
    board = t + UNDER  # heights, from the outside of the floor
    top = board + BOARD_T
    rim = top + layout.TALLEST
    along_x, along_y, along_z = fingers(x0, x1), fingers(y0, y1), fingers(t, rim, 5)
    hooks = (y0 + 9, min(60, y1 - 19))
    # they carry the board where it has no solder; without stops, the second one is against the end wall
    ribs = (0.3, (BOARD_L - 0.3 if layout.STOPS else y1) - t)
    rib_tabs = ((8, 16), (34, 42))
    lips = (x0, BOARD_W - t)  # hold the board's top edge, on each side of the motor
    stops = layout.STOPS  # at the board's bottom edge
    low = (t + 1, t + 6)  # height of the tabs between upright parts
    high = (t + 12, t + 18)
    post_end = min(69.5, y1 - SLIDE - 0.5)  # it must clear the end wall when the lid goes on
    post = (layout.POST_X, post_end - 5.2, post_end)

    floor = rect(x0, x1, y0, y1)
    for a, b in along_y:
        floor += rect(x0 - t, x1 + t, a, b)
    for a, b in along_x:
        floor += rect(a, b, y0 - t, y1 + t)
    for a, b in rib_tabs:
        floor -= rect(a, b, yb, yb + t)
        for y in ribs:
            floor -= rect(a, b, y, y + t)

    cradle, cradles = rect(0, 1, 0, 1), ()
    if layout.MOTOR:  # the motor lies in the notches of two cradles, beside the board
        cradles = layout.CRADLES
        left, right = BOARD_W + 1, x1 - 0.2
        middle, half = (left + right) / 2, (layout.MOTOR[1] + layout.CRADLE_GAP) / 2
        base = t + layout.CRADLE_BASE
        cradle = rect(left, right, t, base + layout.MOTOR[2]) - rect(middle - half, middle + half, base, rim)
        cradle += rect(middle - 3, middle + 3, 0, t + 1)
        for y in cradles:
            floor -= rect(middle - 3, middle + 3, y, y + t)

    side = rect(y0 - t, y1 + t, 0, rim)  # drawn with z upwards
    for a, b in along_y:
        side -= rect(a, b, -1, t)
    for a, b in along_z:
        side -= rect(y0 - t - 1, y0, a, b) + rect(y1, y1 + t + 1, a, b)
    for y in hooks:
        side += rect(y, y + NECK, rim - 1, rim + t + LOOSE + HOOK_T)
        side += rect(y, y + NECK + HOOK, rim + t + LOOSE, rim + t + LOOSE + HOOK_T)
    right = side - rect(yb, yb + t, *low)
    left = side - rect(yb, yb + t, *high)
    if layout.NANO_USB:
        (y, z), (w, h) = layout.NANO_USB, layout.NANO_PLUG
        left -= rect(y - w / 2, y + w / 2, top + z - h / 2, rim if top + z + h / 2 > rim - 3 else top + z + h / 2)
    (y, z), (w, h) = layout.CHARGE_USB, layout.CHARGE_PLUG
    left -= rect(y - w / 2, y + w / 2, top + z - h / 2, top + z + h / 2)
    z = max(rim - 7, min(rim - 6, t + BATTERY[2] + 5))  # clear of the battery
    w, h = SWITCH[4]
    for wall, y in layout.SWITCHES:
        if y is None:
            y = (y0 + yb) / 2
        cut = rect(y - w / 2, y + w / 2, z - h / 2, z + h / 2)
        for s in (-1, 1):
            cut += CrossSection.circle(SWITCH_HOLES[1] / 2, 32).translate((y + s * SWITCH_HOLES[0] / 2, z))
        if wall < 0:
            left -= cut
        else:
            right -= cut

    end = rect(x0, x1, 0, rim)
    for a, b in along_x:
        end -= rect(a, b, -1, t)
    for a, b in along_z:
        end += rect(x0 - t, x1 + t, a, b)
    end_stops = end
    for x in stops:
        end_stops -= rect(x, x + t, *low)

    # divider beside the battery, with a gap for its wires
    if layout.WIRES:
        divider = rect(x0, x1, t, top + 13) - rect(*layout.WIRES, top, rim)
    else:
        divider = rect(x0, x1, t, top) + rect(x0, x1 - 8, t, top + 13)
    divider += rect(x0 - t, x0 + 1, *high) + rect(x1 - 1, x1 + t, *low)
    rib = rect(x0, x1, t, board) + rect(BOARD_W + 0.4, x1, t, top)
    for a, b in rib_tabs:
        divider += rect(a, b, 0, t + 1)
        rib += rect(a, b, 0, t + 1)
    for x in lips:
        divider -= rect(x, x + t, *low)

    lip = rect(yb + t, -0.4, t, top + 4) + rect(yb + t, 1.5, top + 0.4, top + 4) + rect(yb, yb + t + 1, *low)
    stop = rect(BOARD_L + 0.4, y1, t, top) + rect(y1 - 1, y1 + t, *low)

    lid = rect(x0 - t, x1 + t, y0 - t, y1 + t)
    for y in hooks:
        a, b = y - SLIDE - LOOSE, y + NECK + LOOSE
        lid -= rect(x0 - t - 1, x0 + LOOSE, a, b) + rect(x1 - LOOSE, x1 + t + 1, a, b)
    for i in range(5):  # the charger gets warm
        lid -= rect(12 + 5 * i, 14 + 5 * i, *layout.VENTS)
    x, a, b = post
    lid -= rect(x, x + t, a + 1, b - 1)
    # glued under the lid, it keeps the board down
    lid_post = rect(a, b, top + 0.3, rim) + rect(a + 1, b - 1, rim - 1, rim + t)
    key = rect(hooks[0] - SLIDE, hooks[0], rim, rim + t + LOOSE + HOOK_T + 3)

    length, width, belt = LOOP
    bridge = rect(0, length, 0, width)
    spacer = rect(0, (length - belt) / 2, 0, width)
    layers = next(n for n in range(1, 9) if n * t >= BELT)
    return {
        "floor": (floor, "xy", (0,), 1),
        "left wall": (left, "yz", (x0 - t,), 1),
        "right wall": (right, "yz", (x1,), 1),
        "battery end": (end, "xz", (y0 - t,), 1),
        "sensor end": (end_stops, "xz", (y1,), 1),
        "divider": (divider, "xz", (yb,), 1),
        "board rib": (rib, "xz", ribs, 2),
        "lip": (lip, "yz", lips, 2),
        "stop": (stop, "yz", stops, len(stops)),
        "motor cradle": (cradle, "xz", cradles, len(cradles)),
        "lid": (lid, "xy", (rim,), 1),
        "lid post": (lid_post, "yz", (x,), 1),
        "key": (key, "yz", (x0 - t, x1), 2),
        "belt bridge": (bridge, None, (), 1),
        "belt spacer": (spacer, None, (), 2 * layers),
    }


def solids(t, layout=nano):
    """The assembled box, as (name, solid)."""
    out = []
    for name, (shape, plane, positions, _) in parts(t, layout).items():
        for p in positions:
            m = Manifold.extrude(shape, t)
            if plane == "xy":
                m = m.translate((0, 0, p))
            elif plane == "xz":  # (x, z, thickness) to (x, thickness, z)
                m = m.transform([[1, 0, 0, 0], [0, 0, 1, p], [0, 1, 0, 0]])
            else:  # (y, z, thickness) to (thickness, y, z)
                m = m.transform([[0, 0, 1, p], [1, 0, 0, 0], [0, 1, 0, 0]])
            out.append((name, m))
    return out


def problems(t, layout=nano):
    found = [f"the {n} is in several pieces" for n, (s, *_) in parts(t, layout).items() if len(s.decompose()) != 1]
    for (a, m), (b, n) in itertools.combinations(solids(t, layout), 2):
        if (m ^ n).volume() > 0.01:
            found.append(f"the {a} and the {b} overlap")
    if t > 4.4:
        found.append("the ribs under the board would touch its solder joints")
    if t < 2:
        found.append("the wood is too thin for the hooks")
    return found


def sheet(t, kerf, width, layout=nano):
    """Place the parts in rows. Each is grown by half of the width that the laser burns away."""
    items = []
    for name, (shape, _, _, copies) in parts(t, layout).items():
        s = shape.offset(kerf / 2, JoinType.Miter)
        x0, y0, x1, y1 = s.bounds()
        if y1 - y0 > x1 - x0:
            s = s.rotate(90)
            x0, y0, x1, y1 = s.bounds()
        items += [(y1 - y0, x1 - x0, name, s.translate((-x0, -y0)))] * copies
    items.sort(key=lambda i: (-i[0], -i[1]))
    rows, y = [], MARGIN  # each row: next free x, y, height
    placed = []
    for h, w, name, s in items:
        row = next((r for r in rows if r[0] + w + MARGIN <= width), None)
        if row is None:
            if w + 2 * MARGIN > width:
                raise SystemExit(f"The sheet must be at least {w + 2 * MARGIN:.0f} mm wide")
            row = [MARGIN, y, h]
            rows.append(row)
            y += h + MARGIN
        placed.append((name, s.translate((row[0], row[1]))))
        row[0] += w + MARGIN
    return placed, max(r[0] for r in rows), y


def svg(t, kerf, width, layout=nano):
    placed, w, h = sheet(t, kerf, width, layout)
    inside, outside = [], []
    for _, s in placed:
        for loop in s.to_polygons():
            area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, [*loop[1:], loop[0]]))
            path = "M" + "L".join(f"{x:.3f},{y:.3f}" for x, y in loop) + "Z"
            (outside if area > 0 else inside).append(f'<path d="{path}"/>')
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.2f}mm" height="{h:.2f}mm" viewBox="0 0 {w:.2f} {h:.2f}">',
        f"<title>Compass case, {t:g} mm wood, kerf {kerf:g} mm</title>",
        '<g id="1-holes" fill="none" stroke="#ff0000" stroke-width="0.1">',
        *inside,
        '</g>\n<g id="2-outlines" fill="none" stroke="#0000ff" stroke-width="0.1">',
        *outside,
        "</g>\n</svg>\n",
    ]
    return "\n".join(lines), w, h


if __name__ == "__main__":
    ask = argparse.ArgumentParser(description="Laser-cut wooden case for the compass board")
    ask.add_argument("--board", choices=BOARDS, default="nano", help="version of the compass")
    ask.add_argument("--thickness", type=float, action="append", help="of the wood, in mm (default: 2.5 and 3.75)")
    ask.add_argument("--kerf", type=float, default=0.15, help="width that the laser burns away (more: tighter joints)")
    ask.add_argument("--sheet", type=float, default=300, help="width of the sheet")
    args = ask.parse_args()
    layout = BOARDS[args.board]
    for t in args.thickness or (2.5, 3.75):
        if found := problems(t, layout):
            raise SystemExit(f"{t:g} mm: " + "; ".join(found))
        drawing, w, h = svg(t, args.kerf, args.sheet, layout)
        name = f"laser_{t:g}mm.svg"
        (Path(__file__).resolve().parents[1] / args.board / name).write_text(drawing)
        box = Manifold.batch_boolean([m for n, m in solids(t, layout) if n != "key"], OpType.Add)
        b = box.bounding_box()
        size = " x ".join(f"{b[i + 3] - b[i]:.1f}" for i in range(3))
        print(f"{name}: fits on {w:.0f} x {h:.0f} mm of wood; the closed box is {size} mm with its hooks")
