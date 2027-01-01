#!/usr/bin/env python3
"""3D-printed case for the version with a bare ATmega328P (diagrams/atmega328p/board.svg).
Run: uv run --group case case/scripts/atmega328p.py
Writes base.stl and lid.stl in case/atmega328p. The belt clip is the same as for the Nano: case/clip.stl.

Same directions as in nano.py, in mm: x goes right from the board's left edge (USB side),
y goes down from its top edge. Hole A1 is at (3.4, 5.8), and the holes are 2.54 apart.
"""

from pathlib import Path

from manifold3d import CrossSection, Manifold

from nano import (
    BATTERY,
    BOARD_L,
    BOARD_T,
    BOARD_W,
    DIVIDER,
    FIT,
    FLOOR,
    GAP_L,
    HOLDER,
    LIP,
    LIP_T,
    PEG,
    PEG_STEP,
    SNAP,
    SWITCH,
    TOP,
    UNDER,
    WALL,
    R,
    box,
    export,
    real,
    snap,
)

# ---- MEASURE THESE, then run again -------------------------------------------
TALLEST = 17.0  # top of the board to the lid: the Bluetooth module on its socket (about 15.7) + 1
CHARGE_USB = (31.2, 5.3)  # charger's USB-C socket, centre: y, height above the top of the board
CHARGE_PLUG = (15, 11.8)  # opening: high enough for a charger flat on the board or raised on pins
SIDE = 11.2  # room to the right of the board, for the motor and the Bluetooth switch
MOTOR = (10.0, 5.0, 5.0)  # with its rubber sleeve: length, width, height
# ------------------------------------------------------------------------------
NANO_USB = NANO_PLUG = None
GAP_TOP, GAP_BOTTOM = 1.0, 1.5  # nothing overhangs the board; room for its corners in the rounded ones
SWITCHES = ((1, 40),)  # wall (right) and y: the Bluetooth switch
MOTOR_BAY = (4, 25)  # beside the board, far from the sensor
CRADLES = (6.5, 12.0)  # y of the two cradles that hold the motor, 2 mm thick when printed
CRADLE_GAP, CRADLE_BASE = 0.6, 1.5  # wider than the motor; height of the motor above the floor
POST_X = 1  # the post under the wooden lid, between the left wall and the sensor
STOPS = ()  # none in the wooden case: its end wall holds the board's bottom edge
WIRES = (8, 20)  # gap in the divider, for the wires of the battery
VENTS = (24, 39)

X0 = -GAP_L
X1 = X0 + max(BATTERY[0] + HOLDER + 3.8, BOARD_W + GAP_L + SIDE)
Y1 = BOARD_L + GAP_BOTTOM
YB = -GAP_TOP - DIVIDER  # battery side of the divider
Y0 = YB - (BATTERY[1] + 2)
Z_BOARD = FLOOR + UNDER  # underside of the board
Z_TOP = Z_BOARD + BOARD_T
RIM = Z_TOP + TALLEST
XC, YC = (X0 + X1) / 2, (Y0 + Y1) / 2
Z_SW = RIM - 4 - SWITCH[2]  # underside of the switches
Z_SNAP = RIM - LIP + 1.4
SNAPS = [(-1, 2, 20), (-1, 50, 67), (1, Y0 + 8, Y0 + 26), (1, 54, 67)]


def slab(grow, z0, z1):
    """Rounded rectangle: the inside of the box, grown by `grow`."""
    r = max(R - WALL + grow, 0.3)
    core = CrossSection.square((X1 - X0 + 2 * (grow - r), Y1 - Y0 + 2 * (grow - r)))
    c = core.translate((X0 - grow + r, Y0 - grow + r)).offset(r, quality=64)
    return Manifold.extrude(c, z1 - z0).translate((0, 0, z0))


def at_wall(side, d0, d1, y0, y1, z0, z1):
    """Box from d0 to d1 mm inside the left (-1) or right (1) wall; outside if negative."""
    return box(X0 + d0, X0 + d1, y0, y1, z0, z1) if side < 0 else box(X1 - d1, X1 - d0, y0, y1, z0, z1)


def switches():
    return [(side, (Y0 + YB) / 2 if y is None else y) for side, y in SWITCHES]


def make_base():
    m = slab(WALL, 0, RIM) - slab(0, FLOOR, RIM + 1)
    low = FLOOR - 0.5
    add = [box(X0 - 0.5, X1 + 0.5, YB, YB + DIVIDER, low, Z_TOP + 11) - box(*WIRES, YB - 1, 0, Z_TOP, RIM)]
    # the board rests on its edges, where there is no solder
    add += [box(X0 - 0.5, 2.3, a, b, low, Z_BOARD) for a, b in ((0, 6), (42, 48), (64, 70))]
    # on the right, stops for the board; the first two also hold the motor between them
    for a, b, end in (
        (MOTOR_BAY[0] - 2, MOTOR_BAY[0], X1 + 0.5),
        (MOTOR_BAY[1], MOTOR_BAY[1] + 2, X1 + 0.5),
        (56, 62, BOARD_W + 2.5),
    ):
        add += [box(BOARD_W - 2, end, a, b, low, Z_BOARD), box(BOARD_W + 0.5, end, a, b, low, Z_TOP)]
    middle, half = (BOARD_W + 1 + X1) / 2, (MOTOR[1] + CRADLE_GAP) / 2
    for y in CRADLES:  # the motor lies in the notches
        add.append(
            box(BOARD_W + 1, X1 + 0.5, y, y + 2, low, FLOOR + CRADLE_BASE + MOTOR[2])
            - box(middle - half, middle + half, y - 1, y + 3, FLOOR + CRADLE_BASE, RIM)
        )
    for x in (8, 42):  # at the bottom edge
        add += [
            box(x - 3, x + 3, BOARD_L - 2.5, BOARD_L + 2.5, low, Z_BOARD),
            box(x - 3, x + 3, BOARD_L + 0.5, BOARD_L + 2.5, low, Z_TOP),
        ]
    for a, b in ((X0 - 0.5, 3), (47, 50)):  # lips over the corners
        add += [
            box(a, b, YB + 0.5, 2.5, low, Z_BOARD),
            box(a, b, YB + 0.5, -0.4, low, Z_TOP + 2.9),
            box(a, b, YB + 0.5, 1.5, Z_TOP + 0.4, Z_TOP + 2.9),
        ]
    ears, body, high, thick, slot = SWITCH
    for side, y in switches():
        for s in (-1, 1):  # posts with a groove: the switch's ears slide down behind the wall
            a, b = sorted((y + s * (body / 2 + 0.9), y + s * (ears / 2 + 2)))
            c, d = sorted((y + s * (body / 2), y + s * (ears / 2 + 0.5)))
            post = at_wall(side, -0.5, HOLDER, a, b, low, Z_SW + high)
            add.append(post - at_wall(side, 0, thick + 0.4, c, d, Z_SW, RIM))
    for a in add:
        m += a
    for side, y in switches():  # the lever's slot is open at the top; the lid closes it
        m -= at_wall(side, -9, 0.01, y - slot[0] / 2, y + slot[0] / 2, Z_SW + (high - slot[1]) / 2, RIM + 1)
    (y, z), (w, h) = CHARGE_USB, CHARGE_PLUG
    m -= at_wall(-1, -9, 0.01, y - w / 2, y + w / 2, Z_TOP + z - h / 2, Z_TOP + z + h / 2)
    for s, a, b in SNAPS:
        m -= snap(X1 - 0.01 if s > 0 else X0 + 0.01, s, a - 0.5, b + 0.5, Z_SNAP, SNAP + 0.25)
    m -= box(XC - 11, XC + 11, Y1 + WALL - 1.2, Y1 + WALL + 1, RIM - 2, RIM + 1)  # to prise the lid off
    h = PEG / 2 + 0.2
    for i in (-1, 1):
        for j in (-1, 1):
            px, py = XC + i * PEG_STEP / 2, YC + j * PEG_STEP / 2
            m -= box(px - h, px + h, py - h, py + h, -1, FLOOR + 0.01)
    return m


def make_lid():
    """In place on the box; it is turned over for printing."""
    m = slab(WALL, RIM, RIM + TOP)
    m += slab(-FIT, RIM - LIP, RIM + 0.5) - slab(-FIT - LIP_T, RIM - LIP - 1, RIM + 0.5)
    for s, a, b in SNAPS:
        m += snap(X1 - FIT - 0.01 if s > 0 else X0 + FIT + 0.01, s, a, b, Z_SNAP, SNAP + FIT)
    ears, body, high, _, slot = SWITCH
    z = Z_SW + high + 0.3
    for side, y in switches():
        m -= at_wall(side, -0.5, HOLDER + 0.5, y - ears / 2 - 3, y + ears / 2 + 3, RIM - LIP - 1, RIM)
        m += at_wall(side, -WALL, 0, y - slot[0] / 2 + FIT, y + slot[0] / 2 - FIT, z, RIM + 0.5)  # closes the slot
        for s in (-1, 1):  # keep the switch down
            c = y + s * (body / 2 + 3)
            m += at_wall(side, FIT, HOLDER, c - 1.5, c + 1.5, z, RIM + 0.5)
    m += box(4, 11, 65.5, 69.5, Z_TOP + 0.3, RIM + 0.5)  # keeps the board down
    for i in range(5):  # the charger gets warm
        m -= box(6 + 5 * i, 7.8 + 5 * i, *VENTS, RIM - 1, RIM + TOP + 1)
    return m


if __name__ == "__main__":
    here = Path(__file__).resolve().parents[1] / "atmega328p"
    export(here / "base.stl", real(make_base()))
    export(here / "lid.stl", real(make_lid()).rotate((180, 0, 0)))
    print(f"closed box: {X1 - X0 + 2 * WALL:.1f} x {Y1 - Y0 + 2 * WALL:.1f} x {RIM + TOP:.1f} mm, plus the clip")
