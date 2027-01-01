#!/usr/bin/env python3
"""3D-printed case for the compass board: base, snap-on lid and belt clip.
Run: uv run --group case case/scripts/nano.py
Writes base.stl, lid.stl and clip.stl next to this file. All sizes are in mm.

Seen from above, with the Bluetooth module at the top and the USB sockets on the left:
x goes right from the board's left edge, y goes DOWN from the board's top edge.
"""

from pathlib import Path

import numpy as np
import trimesh
from manifold3d import CrossSection, Manifold

# ---- MEASURE THESE, then run again -------------------------------------------
TALLEST = 19.0  # top of the board to the lid: highest part (16) and room for the Nano's USB plug
UNDER = 5.0  # room under the board for solder and wires
BATTERY = (55, 29, 12)  # length, width, thickness
NANO_USB = (28.6, 13.9)  # socket centre: y, height above the top of the board
CHARGE_USB = (52.3, 6.2)  # same for the charger's USB-C socket
NANO_PLUG = (13, 12)  # opening for the cable's plastic end: width, height
CHARGE_PLUG = (15, 10)
# slide switch (SS12F15), lying along the wall: ear to ear, body length, ear width, ear thickness, lever slot
SWITCH = (19.7, 10.6, 4.8, 1.0, (9, 5))
BELT = 5.0  # belt thickness the clip accepts
# ------------------------------------------------------------------------------
BOARD_W, BOARD_L, BOARD_T = 50, 70, 1.6
WALL, FLOOR, TOP, R = 2.2, 2.2, 2.0, 5.0
GAP_L, GAP_TOP, GAP_BOTTOM = 0.8, 4.5, 10.5  # around the board; motor overhangs the top, sensor the bottom
DIVIDER = 1.6
SIDE = 10  # room to the right of the board, in the wooden case
SWITCHES = ((-1, None),)  # wall (left, right) and y; None: above the battery
STOPS = (14, 28)  # at the board's bottom edge, in the wooden case
MOTOR = None  # no cradles: it is soldered to the board
POST_X = 4  # the post under the wooden lid
WIRES = None  # gap in the divider for the battery's wires; None: beside the board
VENTS = (45, 60)
FIT = 0.2  # lid clearance
LIP, LIP_T = 4.0, 1.6
SNAP = 0.5
PEG, PEG_STEP = 4.0, 26
HOLDER = SWITCH[3] + 0.4 + 1.8  # depth of the switch holder, beside the battery

X0 = -GAP_L
X1 = X0 + max(BATTERY[0] + HOLDER + 3.8, BOARD_W + GAP_L + 5.5)
Y1 = BOARD_L + GAP_BOTTOM
YB = -GAP_TOP - DIVIDER  # battery side of the divider
Y0 = YB - (BATTERY[1] + 2)
Z_BOARD = FLOOR + UNDER  # underside of the board
Z_TOP = Z_BOARD + BOARD_T
RIM = Z_TOP + TALLEST
XC, YC = (X0 + X1) / 2, (Y0 + Y1) / 2
Y_SW = (Y0 + YB) / 2  # middle of the switch, in the left wall above the battery
Z_SW = RIM - 4 - SWITCH[2]  # its underside


def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def slab(grow, z0, z1):
    """Rounded rectangle: the inside of the box, grown by `grow`."""
    r = max(R - WALL + grow, 0.3)
    core = CrossSection.square((X1 - X0 + 2 * (grow - r), Y1 - Y0 + 2 * (grow - r)))
    c = core.translate((X0 - grow + r, Y0 - grow + r)).offset(r, quality=64)
    return Manifold.extrude(c, z1 - z0).translate((0, 0, z0))


def snap(x, side, y0, y1, z, size):
    """Horizontal ridge with 45 degree faces, pointing outwards (side = -1 or 1)."""
    c = CrossSection([[(0, -size), (size, 0), (0, size)]])
    m = Manifold.extrude(c, y1 - y0).rotate((90, 0, 0)).translate((0, y1, 0))
    if side < 0:
        m = m.mirror((1, 0, 0))
    return m.translate((x, 0, z))


SNAPS = [(-1, 0, 13), (-1, 60, 74), (1, Y0 + 8, Y0 + 26), (1, 40, 60)]
Z_SNAP = RIM - LIP + 1.4


def make_base():
    m = slab(WALL, 0, RIM) - slab(0, FLOOR, RIM + 1)
    # divider: tall, so the spinning motor cannot touch the battery
    add = [box(X0 - 0.5, X1 + 0.5, YB, YB + DIVIDER, FLOOR - 0.5, Z_TOP + 13)]
    # board rests on strips 2.5 mm wide, under its edge where there are no pads
    add += [box(X0 - 0.5, 2.5, a, b, FLOOR - 0.5, Z_BOARD) for a, b in ((0, 6), (36, 42), (64, 70))]
    for a, b in ((8, 14), (52, 58)):  # right-hand stops
        add += [
            box(BOARD_W - 2.5, BOARD_W + 2.5, a, b, FLOOR - 0.5, Z_BOARD),
            box(BOARD_W + 0.5, BOARD_W + 2.5, a, b, FLOOR - 0.5, Z_TOP),
        ]
    for a, b in ((6, 13), (28, 35)):  # bottom stops
        add += [
            box(a, b, BOARD_L - 2.5, BOARD_L + 2.5, FLOOR - 0.5, Z_BOARD),
            box(a, b, BOARD_L + 0.5, BOARD_L + 2.5, FLOOR - 0.5, Z_TOP),
        ]
    for a, b in ((X0 - 0.5, 3), (47, 50)):  # corner lips, away from the motor
        add += [
            box(a, b, YB + 0.5, 2.5, FLOOR - 0.5, Z_BOARD),
            box(a, b, YB + 0.5, -0.4, FLOOR - 0.5, Z_TOP + 2.9),
            box(a, b, YB + 0.5, 1.5, Z_TOP + 0.4, Z_TOP + 2.9),
        ]
    ears, body, high, thick, slot = SWITCH
    for s in (-1, 1):  # posts with a groove: the switch's ears slide down behind the wall
        a, b = sorted((Y_SW + s * (body / 2 + 0.9), Y_SW + s * (ears / 2 + 2)))
        c, d = sorted((Y_SW + s * (body / 2), Y_SW + s * (ears / 2 + 0.5)))
        post = box(X0 - 0.5, X0 + HOLDER, a, b, FLOOR - 0.5, Z_SW + high)
        add.append(post - box(X0, X0 + thick + 0.4, c, d, Z_SW, RIM))
    for a in add:
        m += a
    # the lever's slot is open at the top; the lid closes it
    m -= box(X0 - 9, X0 + 0.01, Y_SW - slot[0] / 2, Y_SW + slot[0] / 2, Z_SW + (high - slot[1]) / 2, RIM + 1)
    # cables: Nano slot opens at the rim; charger window; battery wires (beside the board)
    y, z = NANO_USB
    m -= box(X0 - 9, X0 + 0.01, y - NANO_PLUG[0] / 2, y + NANO_PLUG[0] / 2, Z_TOP + z - NANO_PLUG[1] / 2, RIM + 1)
    y, z = CHARGE_USB
    m -= box(
        X0 - 9,
        X0 + 0.01,
        y - CHARGE_PLUG[0] / 2,
        y + CHARGE_PLUG[0] / 2,
        Z_TOP + z - CHARGE_PLUG[1] / 2,
        Z_TOP + z + CHARGE_PLUG[1] / 2,
    )
    m -= box(X1 - 8, X1 - 1, YB - 1, YB + DIVIDER + 0.4, Z_TOP, RIM)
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
    y = NANO_USB[0]
    m -= box(X0 - 0.5, X0 + 4, y - 13, y + 13, RIM - LIP - 1, RIM)  # clear of the Nano's socket
    w, z = NANO_PLUG[0] / 2 - FIT, Z_TOP + NANO_USB[1] + NANO_PLUG[1] / 2
    if RIM - z > 1:  # closes the slot above the Nano's plug
        m += box(X0 - WALL, X0, y - w, y + w, z, RIM + 0.5)
    ears, body, high, _, slot = SWITCH
    m -= box(X0 - 0.5, X0 + HOLDER + 0.5, Y_SW - ears / 2 - 3, Y_SW + ears / 2 + 3, RIM - LIP - 1, RIM)
    z = Z_SW + high + 0.3
    m += box(X0 - WALL, X0, Y_SW - slot[0] / 2 + FIT, Y_SW + slot[0] / 2 - FIT, z, RIM + 0.5)  # closes the slot
    for s in (-1, 1):  # keep the switch down
        y = Y_SW + s * (body / 2 + 3)
        m += box(X0 + FIT, X0 + HOLDER, y - 1.5, y + 1.5, z, RIM + 0.5)
    m += box(4, 11, 63.5, 69.5, Z_TOP + 0.3, RIM + 0.5)  # keeps the board down
    for i in range(5):  # the charger gets warm
        m -= box(8 + 5 * i, 9.8 + 5 * i, *VENTS, RIM - 1, RIM + TOP + 1)
    return m


def make_clip():
    """Side view in the x-y plane, lying on its side to print: the layers then run along the spring."""
    t, length, width = 2.6, 46, 36
    g = t + BELT
    c = CrossSection([[(0, 0), (length, 0), (length, t), (0, t)]])
    ang = np.linspace(np.pi / 2, 3 * np.pi / 2, 33)
    ro, ri, cy = (g + t) / 2, BELT / 2, (g + t) / 2
    bend = [(ro * np.cos(a), cy + ro * np.sin(a)) for a in ang]
    bend += [(ri * np.cos(a), cy + ri * np.sin(a)) for a in ang[::-1]]
    c += CrossSection([bend[::-1]]) if CrossSection([bend]).area() <= 0 else CrossSection([bend])
    arm = [
        (-0.1, g),
        (length - 10, g - 1.2),
        (length - 6, g - 2.8),
        (length + 1, g + 1.2),
        (length + 1, g + t + 1.2),
        (length - 6, g + t - 0.6),
        (length - 10, g + t - 0.6),
        (-0.1, g + t),
    ]
    c += CrossSection([arm])
    m = Manifold.extrude(c, width)
    s, mid = PEG_STEP / 2, length / 2
    for i in (-1, 1):
        for j in (-1, 1):  # pegs with a sloping underside print without support
            x, z, h, d = mid + i * s, width / 2 + j * s, PEG / 2, FLOOR - 0.2
            pts = [(x + a, 0.3, z + b) for a in (-h, h) for b in (-h, h)]
            pts += [(x + a, -d, z + b) for a in (-h, h) for b in (-h + d * 0.8, h)]
            m += Manifold.hull_points(pts)
    return m


def to_mesh(m):
    k = m.to_mesh()
    return trimesh.Trimesh(np.asarray(k.vert_properties)[:, :3], np.asarray(k.tri_verts), process=True)


def real(m):
    """y goes down in the photo: flip it so the printed part is not a mirror image."""
    return m.mirror((0, 1, 0))


def export(path, m):
    b = m.bounding_box()
    m = m.translate((-b[0], -b[1], -b[2]))
    mesh = to_mesh(m)
    mesh.export(path)
    print(
        f"{path.name}  {mesh.extents.round(1)} mm  {mesh.volume / 1000:.1f} cm3  "
        f"watertight={mesh.is_watertight}  pieces={len(m.decompose())}"
    )


if __name__ == "__main__":
    here = Path(__file__).resolve().parents[1]
    export(here / "nano" / "base.stl", real(make_base()))
    export(here / "nano" / "lid.stl", real(make_lid()).rotate((180, 0, 0)))
    export(here / "clip.stl", make_clip())
    print(f"closed box: {X1 - X0 + 2 * WALL:.1f} x {Y1 - Y0 + 2 * WALL:.1f} x {RIM + TOP:.1f} mm, plus the clip")
