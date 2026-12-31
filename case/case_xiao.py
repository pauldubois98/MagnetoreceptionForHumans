#!/usr/bin/env python3
"""3D-printed case for the small version with a XIAO nRF52840: no circuit board, each part has its own place.
Run: uv run --group case case/case_xiao.py
Writes xiao_base.stl, xiao_motor_holder.stl, xiao_tray.stl and xiao_lid.stl next to this file.
The belt clip is the one of the larger case: clip.stl. All sizes are in mm.

Seen from above, with the USB socket on the left and the motor at the top:
x goes right from the left wall, y goes DOWN from the top wall, z goes up from the outside of the floor.
The floor is on the belt side. From the floor up: electronics, tray, battery, lid.
"""

from pathlib import Path

import numpy as np
import trimesh
from manifold3d import CrossSection, Manifold

# ---- MEASURE THESE, then run again -------------------------------------------
# The motor. After a change here, only xiao_motor_holder.stl has to be printed again.
#   flat coin:             ("coin", diameter, thickness)
#   cylinder with weight:  ("cylinder", diameter, body length, weight diameter, weight length with its shaft)
MOTOR = ("coin", 10.0, 2.7)
BATTERY = (51.0, 34.5, 6.3)  # length, width, thickness (EEMB 603449)
SENSOR = (14.5, 13.5, 1.6)  # GY-271: along the row of holes, across it, thickness of its board
USB_PLUG = (13.0, 7.0)  # opening for the cable's plastic end: width, height
# ------------------------------------------------------------------------------
XIAO = (21.0, 17.8, 1.0)  # length, width, thickness of its board
XIAO_USB = 3.2  # height of its USB socket
WALL, FLOOR, TOP, R = 2.2, 2.2, 1.6, 3.0  # FLOOR must stay 2.2 for the pegs of the clip
ROOM = 8.0  # height of the electronics: enough for a motor 7 mm thick
TRAY = 1.0
SWELL = 0.7  # free space above the battery: batteries swell a little with age
FIT = 0.2
TAB, TAB_T, SNAP = 6.0, 1.4, 0.35  # tabs of the lid
PEG, PEG_STEP = 4.0, 26  # same as the clip

W = BATTERY[1] + 2.0  # inside of the box
L = BATTERY[0] + 6.0  # with room for the wires of the battery at the motor end
Z_TRAY = FLOOR + ROOM
Z_BAT = Z_TRAY + TRAY
RIM = Z_BAT + BATTERY[2] + SWELL
BAY = (28.0, 14.0)  # place of the motor holder, in the top left corner
UNDER = 1.8  # room under the XIAO for the battery wires
XIAO_X, XIAO_Y = 0.3, 22.8  # top left corner of its board
Z_XIAO = FLOOR + UNDER
SENSOR_X, SENSOR_Y = W - 0.3 - SENSOR[0], L - 0.3 - SENSOR[1]
Z_SENSOR = FLOOR + 1.5
Z_SNAP = RIM - TAB + 1.4
BAT_Y = L - FIT - TAB_T - 0.2 - BATTERY[0]  # motor end of the battery
WIRES = (W - 8.5, W + 1.0, 4.0)  # notch of the tray for the battery wires: x from, x to, depth


def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def disc(x, y, d, z0, z1):
    return Manifold.cylinder(z1 - z0, d / 2, quality=96).translate((x, y, z0))


def slab(grow, z0, z1):
    """Rounded rectangle: the inside of the box, grown by `grow`."""
    r = max(R - WALL + grow, 0.3)
    core = CrossSection.square((W + 2 * (grow - r), L + 2 * (grow - r)))
    c = core.translate((r - grow, r - grow)).offset(r, quality=64)
    return Manifold.extrude(c, z1 - z0).translate((0, 0, z0))


def ridge(y, x0, x1, side, size):
    """Horizontal ridge along x with 45 degree faces, pointing outwards (side = -1 at the motor end, 1 at the other)."""
    pts = [(x, y + dy * side, Z_SNAP + dz) for x in (x0, x1) for dy, dz in ((0, -size), (size, 0), (0, size))]
    return Manifold.hull_points(pts)


# tabs of the lid: end of the box, x from, x to. They leave the battery wires free.
TABS = [(-1, FIT, 23.0), (1, FIT, 12.0), (1, W - 12.0, W - FIT)]


def make_base():
    m = slab(WALL, 0, RIM) - slab(0, FLOOR, RIM + 1)
    f = FLOOR - 0.5
    bx, by = BAY
    xr, yb = XIAO_X + XIAO[0], XIAO_Y + XIAO[1]
    low = Z_XIAO + XIAO[2] + 0.8  # stops that wires can pass over
    slow = Z_SENSOR + SENSOR[2] + 0.8
    m += box(9, 13, by, by + 1.2, f, Z_TRAY) + box(23, 27, by, by + 1.2, f, Z_TRAY)  # motor holder
    m += box(bx, bx + 1.2, 5, 10, f, Z_TRAY)
    # XIAO: strips under its two short ends, where it has no solder, and stops around it
    m += box(-0.5, 2.1, XIAO_Y, yb, f, Z_XIAO) + box(xr - 1.6, xr + 0.2, XIAO_Y, yb, f, Z_XIAO)
    m += box(xr + 0.2, xr + 1.4, XIAO_Y + 4, yb - 4, f, low)
    m += box(-0.5, 2.1, XIAO_Y - 1.4, XIAO_Y - 0.2, f, Z_TRAY) + box(-0.5, 2.1, yb + 0.2, yb + 1.4, f, Z_TRAY)
    m += box(xr - 1.6, xr + 0.2, XIAO_Y - 1.4, XIAO_Y - 0.2, f, low)
    m += box(xr - 1.6, xr + 0.2, yb + 0.2, yb + 1.4, f, low)
    # sensor: strips under its sides, stops at the left and by the row of holes
    sx, sy = SENSOR_X, SENSOR_Y
    m += box(sx - 0.2, sx + 1.5, sy + 3, L + 0.5, f, Z_SENSOR) + box(W - 1.8, W + 0.5, sy + 3, L + 0.5, f, Z_SENSOR)
    m += box(sx - 1.6, sx - 0.2, sy + 4, L + 0.5, f, Z_TRAY)
    m += box(sx - 0.2, sx + 1, sy - 1.4, sy - 0.2, f, slow) + box(W - 1.3, W + 0.5, sy - 1.4, sy - 0.2, f, slow)
    # more columns that carry the tray
    m += box(W - 1.3, W + 0.5, 19, 22, f, Z_TRAY) + box(W - 1.3, W + 0.5, 32, 35, f, Z_TRAY)
    m += box(-0.5, 1.5, L - 3, L + 0.5, f, Z_TRAY)
    m = m ^ slab(WALL, 0, RIM)
    yc, zc = XIAO_Y + XIAO[1] / 2, Z_XIAO + XIAO[2] + XIAO_USB / 2
    w, h = USB_PLUG
    m -= box(-9, 0.01, yc - w / 2, yc + w / 2, zc - h / 2, zc + h / 2)
    for s, a, b in TABS:
        m -= ridge(L - 0.01 if s > 0 else 0.01, a - 0.5, b + 0.5, s, SNAP + 0.2)
    m -= box(W / 2 - 5, W / 2 + 5, L + WALL - 1.2, L + WALL + 1, RIM - 1.6, RIM + 1)  # to prise the lid off
    h = PEG / 2 + 0.2
    for i in (-1, 1):
        for j in (-1, 1):
            px, py = W / 2 + i * PEG_STEP / 2, L / 2 + j * PEG_STEP / 2
            m -= box(px - h, px + h, py - h, py + h, -1, FLOOR + 0.01)
    return m


def make_motor_holder():
    """A plate that fills the motor's place, with a holder made for one motor."""
    w, d = BAY[0] - FIT, BAY[1] - FIT
    z = FLOOR + 1.0
    m = box(FIT, w, FIT, d, FLOOR, z)
    kind, dia, *size = MOTOR
    if kind == "coin":
        x, y = 1.5 + dia / 2 + 0.2, BAY[1] / 2
        if dia + 3 > BAY[1] - 2 * FIT or size[0] > ROOM - 1.2:
            raise SystemExit("This coin motor is too large for the holder")
        m += disc(x, y, dia + 2.8, z - 0.5, z + min(size[0], 2.4)) - disc(x, y, dia + 0.3, z, Z_TRAY)
        m -= box(x + dia / 2 - 2, x + dia, y - 2, y + 2, z, Z_TRAY)  # the motor's wires
    elif kind == "cylinder":
        body, weight, tail = size
        big = max(dia, weight + 0.6)
        if body + tail + 1.5 > w - FIT or big + 1.0 > ROOM or dia + 3 > BAY[1] - 2 * FIT:
            raise SystemExit("This cylinder motor is too large for the holder")
        # the weight turns freely at the left; the body is pressed into a cradle from above
        y, axis, x0 = BAY[1] / 2, FLOOR + 0.3 + big / 2, FIT + 1.0 + tail
        cradle = box(x0 + 0.5, x0 + body - 0.5, y - dia / 2 - 1.4, y + dia / 2 + 1.4, z - 0.5, axis + dia * 0.2)
        rod = Manifold.cylinder(body + 40, dia / 2 + 0.05, quality=96).rotate((0, 90, 0))
        m += cradle
        m -= rod.translate((x0, y, axis))
        turn = Manifold.cylinder(tail + 30, weight / 2 + 0.6, quality=96).rotate((0, 90, 0))
        m -= turn.translate((x0 - tail - 30, y, axis))
    else:
        raise SystemExit("MOTOR must be a coin or a cylinder")
    for x0 in (FIT, w - 1.6):  # the tray keeps the holder down by its corners
        for y0 in (FIT, d - 1.6):
            m += box(x0, x0 + 1.6, y0, y0 + 1.6, FLOOR, Z_TRAY - 0.1)
    return m ^ slab(-FIT, 0, RIM)


def make_tray():
    """The wall between the battery and the electronics. Its feet keep the XIAO and the sensor down."""
    m = slab(-FIT, Z_TRAY, Z_BAT)
    m -= box(WIRES[0], WIRES[1], -1, WIRES[2], 0, RIM)
    z = Z_TRAY + 0.3
    top = Z_XIAO + XIAO[2] + 0.1
    xr, yb, yc = XIAO_X + XIAO[0], XIAO_Y + XIAO[1], XIAO_Y + XIAO[1] / 2
    m += box(1.5, 5, yc - 3, yc + 3, top + XIAO_USB, z)
    m += box(xr - 1.4, xr - 0.1, XIAO_Y + 0.2, XIAO_Y + 1.7, top, z)
    m += box(xr - 1.4, xr - 0.1, yb - 1.7, yb - 0.2, top, z)
    s = Z_SENSOR + SENSOR[2] + 0.1
    for x in (SENSOR_X + 0.2, SENSOR_X + SENSOR[0] - 1.7):
        m += box(x, x + 1.5, L - 2.2, L - 0.7, s, z)
    return m


def make_lid():
    """In place on the box; it is turned over for printing."""
    m = slab(WALL, RIM, RIM + TOP)
    frame = slab(-FIT, RIM - TAB, RIM + 0.5)
    for s, a, b in TABS:
        y0, y1 = (0, FIT + TAB_T) if s < 0 else (L - FIT - TAB_T, L)
        m += frame ^ box(a, b, y0, y1, 0, RIM + 1)
        r = 3.0 if a < 1 or b > W - 1 else 0  # the ridge stays off the round corners
        lo, hi = (a + r if a < 1 else a), (b - r if b > W - 1 else b)
        m += ridge(L - FIT - 0.01 if s > 0 else FIT + 0.01, lo, hi, s, SNAP + FIT)
    for a, b in ((3, 8), (19, 23)):  # keep the battery at its end; its wires pass below
        m += box(a, b, FIT + 0.5, BAT_Y - 0.2, RIM - 3, RIM + 0.5)
    return m


def to_mesh(m):
    k = m.to_mesh()
    return trimesh.Trimesh(np.asarray(k.vert_properties)[:, :3], np.asarray(k.tri_verts), process=True)


def real(m):
    """y goes down in the drawings: flip it so the printed part is not a mirror image."""
    return m.mirror((0, 1, 0))


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    parts = {
        "base": real(make_base()),
        "motor_holder": real(make_motor_holder()),
        "tray": real(make_tray()).rotate((180, 0, 0)),
        "lid": real(make_lid()).rotate((180, 0, 0)),
    }
    for name, m in parts.items():
        b = m.bounding_box()
        mesh = to_mesh(m.translate((-b[0], -b[1], -b[2])))
        mesh.export(here / f"xiao_{name}.stl")
        print(
            f"xiao_{name}.stl  {mesh.extents.round(1)} mm  {mesh.volume / 1000:.1f} cm3  "
            f"watertight={mesh.is_watertight}  pieces={len(m.decompose())}"
        )
    print(f"closed box: {W + 2 * WALL:.1f} x {L + 2 * WALL:.1f} x {RIM + TOP:.1f} mm, plus the clip")
