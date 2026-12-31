#!/usr/bin/env python3
"""Live view and recorder for the compass sensor.
Run: uv run app/live_view.py [port]    then open http://localhost:8765
port: a USB port such as /dev/ttyUSB0, or the address of a paired Bluetooth module.
Without it, choose the device on the page.
Recordings are saved as CSV files in recordings/.
recommended_settings.json holds the recommended settings, in the format the page exports."""

import csv
import glob
import json
import math
import re
import socket
import statistics
import subprocess
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import serial

import board_update

WEB = 8765
PROJECT = Path(__file__).resolve().parent.parent
PAGE = PROJECT / "docs"  # shared with the phone version, where docs/board.js does the work of this file
FIRMWARE = PAGE / "firmware_nano.hex"
RECOMMENDED = PAGE / "recommended_settings.json"
OUT = PROJECT / "recordings"
LINE = re.compile(r"X: (-?\d+) Y: (-?\d+) Z: (-?\d+)(?: A: (-?\d+))?")
lock = threading.Lock()
rows = deque(maxlen=3000)  # (n, t, x, y, z, event)
state = {
    "n": 0,
    "status": "connecting",
    "rec": None,
    "rec_t0": 0,
    "note": "",
    "serial": None,
    "reply": [0, ""],  # last answer to a command, with a counter
    "port": sys.argv[1] if len(sys.argv) > 1 else "",
    "want": len(sys.argv) > 1,
    "front": None,  # forward direction in sensor axes, as reported by the Arduino
    "side": None,  # the same for the wearer's right
    "patterns": None,  # north and south: {"ms", "strength", "count", "curve"}
    "curves": None,  # None until the board says it has them
    "detect": None,  # when to buzz, in the order of DETECT
    "arrow": None,  # the board's virtual arrow, degrees
    "shown": 0,  # how many times the board has sent its settings
    "calibrating": 0,  # when the Arduino last said it was calibrating
    "update": False,
    "progress": "",  # sending a new program to the board
    "gen": 0,
}  # changes whenever the user connects, disconnects or switches
T0 = time.time()
# Settings of the hills (see main.cpp), with their limits
DETECT = {
    "north_width": (10, 80),
    "north_height": (5, 80),
    "south_width": (10, 80),
    "south_height": (5, 80),
    "speed": (1, 25),
    "smoothing": (1, 10),
    "away": (0, 90),
    "pause": (0, 10000),
    "tilt": (0, 60),
    "early": (0, 20),
}
ALIVE = 30  # seconds: the board switches its Bluetooth pin off after 2 minutes without a command
HELLO = b"\nstream on\nshow\n"


def add(x, y, z, event=""):
    with lock:
        state["n"] += 1
        row = (state["n"], round(time.time() - T0, 3), x, y, z, event)
        rows.append(row)
        if state["rec"] is not None:
            state["rec"].append(row)


class Bluetooth:
    """The parts of serial.Serial used here, over a direct Bluetooth connection."""

    def __init__(self, address):
        self.sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        self.buf = b""
        try:
            self.sock.settimeout(10)
            self.sock.connect((address, 1))
            self.sock.settimeout(1)
        except OSError:
            self.sock.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.sock.close()

    def write(self, data):
        self.sock.sendall(data)

    def read(self, n):
        if not self.buf:
            self.sock.settimeout(0.05)
            try:
                self.buf = self.sock.recv(512)
                if not self.buf:
                    raise OSError("Bluetooth link closed")
            except TimeoutError:
                return b""
            finally:
                self.sock.settimeout(1)
        data, self.buf = self.buf[:n], self.buf[n:]
        return data

    def readline(self):
        while b"\n" not in self.buf:
            try:
                data = self.sock.recv(512)
            except TimeoutError:
                return b""
            if not data:
                raise OSError("Bluetooth link closed")
            self.buf += data
        line, self.buf = self.buf.split(b"\n", 1)
        return line + b"\n"


def connect(port):
    if re.fullmatch(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", port):
        return Bluetooth(port)
    return serial.Serial(port, 9600, timeout=1)


def bluetoothctl(*args):
    try:
        return subprocess.run(
            ["bluetoothctl", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=4
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def devices():
    """USB ports, and paired Bluetooth devices that offer a serial port."""
    found = [{"port": p, "name": "USB " + p} for p in sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))]
    for mac, name in re.findall(r"Device ([0-9A-F:]{17}) (.*)", bluetoothctl("devices", "Paired")):
        if "Serial Port" in bluetoothctl("info", mac):
            found.append({"port": mac, "name": f"Bluetooth {name.strip()} ({mac})"})
    if state["port"] and state["port"] not in [d["port"] for d in found]:
        found.append({"port": state["port"], "name": state["port"] + " (not found)"})
    return found


def reader():
    while True:
        gen, port = state["gen"], state["port"]
        if not state["want"]:
            state["status"] = "disconnected" if port else "choose a device"
            time.sleep(0.1)
            continue
        linked = False
        try:
            if not state["status"].startswith("cannot connect"):
                state["status"] = "connecting"
            with connect(port) as s:
                if state["gen"] == gen:
                    linked = True
                    state["status"], state["serial"] = "waiting for data", s
                    s.write(HELLO)  # needed over Bluetooth
                heard = time.time()
                while state["gen"] == gen:
                    if time.time() - heard > ALIVE and not state["update"]:
                        s.write(b"\n")
                        heard = time.time()
                    if state["update"]:
                        update(s)
                    handle(s)
                if linked:
                    state["serial"] = None
                    s.write(b"\nstream off\n")
                    add(None, None, None, "disconnected")
        except (serial.SerialException, OSError) as e:
            state["serial"] = None
            if linked:
                add(None, None, None, "link lost")
            if state["gen"] == gen:
                state["status"] = f"cannot connect, still trying ({getattr(e, 'strerror', None) or e})"
                time.sleep(0.5)


class UsbLink:
    def __init__(self, s):
        self.s, self.write = s, s.write

    def read(self, n):
        self.s.timeout = 0.05
        data = self.s.read(1)
        self.s.timeout = 1
        return data + self.s.read(min(n - 1, self.s.in_waiting)) if data else data


def update(s):
    """Sends FIRMWARE. The board may be running, or waiting after an interrupted update."""

    def progress(done, total):
        state["progress"] = f"Updating, do not switch off: {100 * done // total}%"

    state["status"] = "updating the board"
    state["progress"] = "Asking the board to get ready…"
    try:
        image = board_update.load_hex(FIRMWARE)
        link = s if isinstance(s, Bluetooth) else UsbLink(s)
        s.write(b"\nupdate\n")
        heard, end = b"", time.time() + 3
        while b"ready for update" not in heard and time.time() < end:
            heard += link.read(200)
            if b"only be updated over USB" in heard or b"# commands" in heard:
                raise board_update.UpdateError("The board does not have the new bootloader or program yet")
        sent = board_update.Updater(link, progress).run(image)
        state["progress"] = (
            f"✓ Updated: {sent} of {len(image) // board_update.PAGE} blocks had to be sent"
            if sent
            else "✓ Already up to date"
        )
        time.sleep(1.5)  # the program starts
        s.write(HELLO)
    except (board_update.UpdateError, FileNotFoundError) as e:
        state["progress"] = f"⚠ Update failed: {e}. Press the button to try again."
    except (serial.SerialException, OSError):
        state["progress"] = "⚠ The link was lost. Once reconnected, press the button again."
        raise
    finally:
        state["update"] = False


def handle(s):
    raw = s.readline()
    text = raw.decode("latin1").strip()
    m = LINE.fullmatch(text)
    if m:
        state["status"] = "ok"
        add(*map(int, m.groups()[:3]))
        state["arrow"] = None if m[4] is None else int(m[4])
    elif text in ("# ok", "# finish calibrating first"):
        state["reply"] = [state["reply"][0] + 1, text[2:]]
    elif text.startswith("# detect ") and len(text.split()) == 12:
        state["detect"] = dict(zip(DETECT, map(int, text.split()[2:])))
    elif text.startswith("# curves "):
        found = dict(re.findall(r"(north|south) (off|[0-9A-F]{32})(?= |$)", text))
        if len(found) == 2:
            state["curves"] = {n: None if c == "off" else list(bytes.fromhex(c)) for n, c in found.items()}
    elif text.startswith("# "):
        if text.startswith("# commands"):  # unknown command
            state["reply"] = [state["reply"][0] + 1, text[2:]]
        state["note"] = text[2:]
        axes = re.search(r"front (\S+) (\S+) (\S+), side (\S+) (\S+) (\S+)", text)
        pulses = re.findall(r"(north|south) (\d+) ms (\d+)% x(\d+)", text)
        if axes and len(pulses) == 2:
            v = [float(v) for v in axes.groups()]
            state["front"], state["side"] = v[:3], v[3:]
            state["patterns"] = {n: {"ms": int(ms), "strength": int(s), "count": int(c)} for n, ms, s, c in pulses}
            state["shown"] += 1
        if text.startswith("# calibrating"):
            state["calibrating"] = time.time()
        if text.startswith("# sensor "):
            add(None, None, None, "restarted")
    elif text.startswith("BUZZ") or text in ("REINIT", "sensor error"):
        if not text.startswith("BUZZ"):
            state["status"] = "sensor not answering"
        add(None, None, None, text)
    elif not raw:
        state["status"] = "no data from the Arduino"
        s.write(HELLO)  # lost if the Arduino was still starting


def axis(i, v):
    return ("+" if v[i] > 0 else "-") + "xyz"[i]


def axes_from_roll(start, roll):
    """Forward and up sensor axes. start: reading in the worn position, facing north.
    roll: readings while the box rolls around its forward axis, which keeps pointing north.
    The field along that axis stays constant and positive. Returns (front, up, problem)."""
    size = math.hypot(*start)
    spread = [statistics.pstdev(c) for c in zip(*roll)]
    front, second, _ = sorted(range(3), key=lambda i: spread[i])
    if spread[second] < 0.2 * size:
        return None, None, "The box was not rolled far enough. Try a full turn."
    if spread[front] > 0.5 * spread[second]:
        return None, None, "No axis stayed steady. Keep the same side pointing north while you roll the box."
    along = statistics.fmean(r[front] for r in roll)
    if abs(along) > 0.7 * size:
        return (
            None,
            None,
            "The box seems to have turned flat, like a compass. Roll it sideways instead, still pointing north.",
        )
    if abs(along) < 0.22 * size:
        return None, None, "The box seems to have rolled around an east-west line. Point it north and try again."
    up = max((i for i in range(3) if i != front), key=lambda i: abs(start[i]))
    return ("+" if along > 0 else "-") + "xyz"[front], axis(up, [-v for v in start]), None


def flattest(points):
    """Direction in which the points vary least (unit vector), their mean, and the
    spread along the directions of least and middle spread. Jacobi eigenvalue method."""
    mean = [statistics.fmean(c) for c in zip(*points)]
    m = [[statistics.fmean((p[i] - mean[i]) * (p[j] - mean[j]) for p in points) for j in range(3)] for i in range(3)]
    v = [[float(i == j) for j in range(3)] for i in range(3)]
    for _ in range(12):
        for i, j in ((0, 1), (0, 2), (1, 2)):
            if abs(m[i][j]) < 1e-9:
                continue
            a = math.atan2(2 * m[i][j], m[j][j] - m[i][i]) / 2
            c, s = math.cos(a), math.sin(a)
            for k in range(3):
                m[k][i], m[k][j] = c * m[k][i] - s * m[k][j], s * m[k][i] + c * m[k][j]
            for k in range(3):
                m[i][k], m[j][k] = c * m[i][k] - s * m[j][k], s * m[i][k] + c * m[j][k]
            for k in range(3):
                v[k][i], v[k][j] = c * v[k][i] - s * v[k][j], s * v[k][i] + c * v[k][j]
    low, middle, _ = sorted(range(3), key=lambda i: m[i][i])
    return [v[k][low] for k in range(3)], mean, math.sqrt(max(0, m[low][low])), math.sqrt(max(0, m[middle][middle]))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def unit(a):
    size = math.sqrt(dot(a, a))
    return [x / size for x in a]


def axes_from_turn(points, front):
    """Exact forward and up directions, from readings during a full turn on the spot.
    Only the horizontal part of the field changes, so the steady direction is vertical;
    the field points down here (Europe), which tells up from down.
    front: roughly known forward direction. Returns (front, up, problem)."""
    up, mean, wobble, swing = flattest(points)
    size = statistics.fmean(math.sqrt(dot(p, p)) for p in points)
    if swing < 0.15 * size:
        return None, None, "That was not a full turn. Turn all the way round, back to where you started."
    if wobble > 0.45 * swing or abs(dot(mean, up)) < 0.6 * size:
        return None, None, "The box moved too much. Keep it still on your body while you turn on the spot."
    if dot(mean, up) > 0:
        up = [-x for x in up]
    # every direction must have been faced: look for a gap seen from the middle of the circle
    a = unit(cross(up, [float(i == min(range(3), key=lambda k: abs(up[k]))) for i in range(3)]))
    b = cross(up, a)
    flat = [(dot(p, a), dot(p, b)) for p in points]
    ca, cb = ((max(c) + min(c)) / 2 for c in zip(*flat))
    seen = sorted(math.atan2(y - cb, x - ca) for x, y in flat)
    if max([q - p for p, q in zip(seen, seen[1:])] + [seen[0] + 2 * math.pi - seen[-1]]) > math.radians(60):
        return None, None, "That was not a full turn. Turn all the way round, back to where you started."
    lean = dot(front, up)
    if abs(lean) > 0.7:
        return None, None, "The forward axis turns out to be vertical. Do step 1 again."
    return unit([f - lean * u for f, u in zip(front, up)]), up, None


ROLL = 12  # seconds of rolling, after 1 s held still
TURN = 20  # seconds for a full turn


def learn(step):
    """Works out the orientation and sends it.
    north: call after 1 s held still facing north, then ROLL s of rolling the box.
    turn: call after TURN s of turning on the spot, wearing the box."""
    port = state["serial"]
    if port is None:
        return {"error": "Not connected"}
    if time.time() - state["calibrating"] < 5:
        return {"error": "Finish the calibration first"}
    if state["front"] is None:
        return {"error": "The board has not sent its settings yet. Try again."}
    since = time.time() - T0 - (ROLL + 1 if step == "north" else TURN)
    with lock:
        recent = [r[1:] for r in rows if r[1] > since - 4]
    pts, quiet = [], 0
    for t, x, y, z, event in recent:
        if event.startswith("BUZZ ") and state["patterns"] and step == "turn":
            p = state["patterns"][event[5:]]  # the motor disturbs the sensor
            quiet = t + p["count"] * (p["ms"] + 150) / 1000 + 0.2
        if x is not None and t > max(since, quiet):
            pts.append((t, x, y, z))
    if len(pts) < 80:
        return {"error": "Too few readings arrived. Check the connection and try again."}
    points = [p[1:] for p in pts]
    if step == "north":
        still = [p[1:] for p in pts if p[0] < since + 1]
        if len(still) < 8:
            return {"error": "Too few readings arrived. Check the connection and try again."}
        if max(statistics.pstdev(c) for c in zip(*still)) > 200:
            return {"error": "The box was moving when it should be still. Try again."}
        front, up, problem = axes_from_roll([statistics.median(c) for c in zip(*still)], points)
        command = f"orient {front} {up}"
    else:
        front, up, problem = axes_from_turn(points, state["front"])
        if not problem:
            command = "axes " + " ".join(str(round(1000 * v)) for v in front + up)
    if problem:
        return {"error": problem}
    if step == "north":
        front = [(1 if front[0] == "+" else -1) * (front[1] == c) for c in "xyz"]
    return send_axes(port, command, front)


def send_axes(port, command, front):
    before = state["shown"]
    state["note"] = ""
    try:
        port.write(command.encode() + b"\n")
    except (serial.SerialException, OSError):
        return {"error": "Not connected"}
    end = time.time() + 3
    while state["shown"] == before and "commands" not in state["note"] and time.time() < end:
        time.sleep(0.05)
    if "commands" in state["note"]:
        return {"error": OLD}
    if state["shown"] == before or max(abs(a - b) for a, b in zip(front, state["front"])) > 0.02:
        return {"error": "The board did not confirm. Try again."}
    return {"ok": True}


OLD = "This board has an older program: press “Update the board” first"


def set_axes(want):
    """Orientation typed by hand: the axes of the box nearest to forward and up, and how
    far the top of the box leans forward and to the right, in degrees."""
    try:
        v = []
        for name in (want["front"], want["up"]):
            assert re.fullmatch(r"[+-][XYZ]", name)
            v.append([(1.0 if name[0] == "+" else -1.0) * (name[1] == c) for c in "XYZ"])
        lean = [float(want["forward"]), float(want["right"])]
        assert all(abs(a) <= 45 for a in lean)
    except (KeyError, TypeError, ValueError, AssertionError):
        return {"error": "Leans must be between -45 and 45 degrees"}
    front, up = v
    if dot(front, up):
        return {"error": "Forward and up must be different axes"}
    right = cross(front, up)
    a, b = (math.tan(math.radians(x)) for x in lean)
    up = unit([u - a * f - b * s for u, f, s in zip(up, front, right)])
    k = dot(front, up)
    front = unit([f - k * u for f, u in zip(front, up)])
    if state["serial"] is None:
        return {"error": "Not connected"}
    return send_axes(state["serial"], "axes " + " ".join(str(round(1000 * x)) for x in front + up), front)


def set_detect(want):
    try:
        v = {k: int(want[k]) for k in DETECT}
        assert all(low <= v[k] <= high for k, (low, high) in DETECT.items())
    except (KeyError, TypeError, ValueError, AssertionError):
        return {"error": "One of the values is out of range"}
    if state["serial"] is None:
        return {"error": "Not connected"}
    if state["detect"] is None:
        return {"error": OLD}
    for k in ("north", "south"):  # the board does the same
        v[k + "_height"] = max(v[k + "_height"], math.ceil(v[k + "_width"] * 0.4 - 1e-6))
    state["detect"] = {}
    try:
        state["serial"].write(("detect " + " ".join(map(str, v.values()))).encode() + b"\n")
    except (serial.SerialException, OSError):
        return {"error": "Not connected"}
    end = time.time() + 3
    while state["detect"] != v and time.time() < end:
        time.sleep(0.02)
    return {"ok": True} if state["detect"] == v else {"error": "The board did not confirm. Try again."}


def set_pattern(want):
    """Saves how one direction buzzes, and checks that the board has it."""
    try:
        which, curve = want["which"], want["curve"]
        ms, strength, count = int(want["ms"]), int(want["strength"]), int(want["count"])
        if curve is not None:
            curve = [int(v) for v in curve]
        assert which in ("north", "south") and 50 <= ms <= 3000 and 0 <= strength <= 100 and 1 <= count <= 5
        assert curve is None or (len(curve) == 16 and all(0 <= v <= 100 for v in curve))
    except (KeyError, TypeError, ValueError, AssertionError):
        return {"error": "Length must be 50 to 3000 ms, strength 0 to 100 %, repeats 1 to 5"}
    port = state["serial"]
    if port is None:
        return {"error": "Not connected"}
    if curve is not None and state["curves"] is None:
        return {"error": OLD}
    commands = [f"{which} {ms} {strength} {count}"]
    if curve is not None:
        commands.append(f"curve {which} {bytes(curve).hex()}")
    basic = {"ms": ms, "strength": strength, "count": count}
    try:
        for c in commands:
            before = state["shown"]
            port.write(c.encode() + b"\n")
            end = time.time() + 3
            while state["shown"] == before and time.time() < end:
                time.sleep(0.02)
        end = time.time() + 1
        while time.time() < end:  # the curves come on the next line
            if (state["patterns"] or {}).get(which) == basic and (state["curves"] or {which: None})[which] == curve:
                return {"ok": True}
            time.sleep(0.02)
    except (serial.SerialException, OSError):
        return {"error": "Not connected"}
    return {"error": "The board did not confirm. Try again."}


FORMAT = "human-compass-settings"
PATTERN = {"ms": (50, 3000), "strength": (0, 100), "count": (1, 5)}


def export_settings():
    """What the board has now, in the format of recommended_settings.json."""
    if state["serial"] is None or not state["patterns"] or not state["front"] or not state["side"]:
        return {"error": "Not connected, or the board has not sent its settings yet"}
    if state["curves"] is None or not state["detect"]:
        return {"error": OLD}
    return {
        "format": FORMAT,
        "version": 1,
        "exported": time.strftime("%Y-%m-%d %H:%M:%S"),
        "vibration": {n: {**state["patterns"][n], "curve": state["curves"][n]} for n in ("north", "south")},
        "detection": state["detect"],
        "direction": {
            "front": state["front"],
            "up": [round(v, 3) + 0.0 for v in unit(cross(state["side"], state["front"]))],
        },
    }


def check_settings(want):
    """Returns the settings found in a file, all checked. Raises ValueError with the reason."""

    def section(value, name):
        if not isinstance(value, dict):
            raise ValueError(f"“{name}” is missing or is not a group of values")
        return value

    def whole(group, key, low, high, name):
        v = group.get(key)
        if type(v) is not int or not low <= v <= high:
            raise ValueError(f"{name}: “{key}” must be a whole number from {low} to {high}")
        return v

    if not isinstance(want, dict) or want.get("format") != FORMAT:
        raise ValueError("This is not a compass settings file")
    if want.get("version") != 1:
        raise ValueError("This file was made by a newer version of this page")
    found = {}
    if "vibration" in want:
        found["vibration"] = {}
        for n in ("north", "south"):
            group = section(section(want["vibration"], "vibration").get(n), n + " vibration")
            curve = group.get("curve")
            if curve is not None and not (
                isinstance(curve, list) and len(curve) == 16 and all(type(v) is int and 0 <= v <= 100 for v in curve)
            ):
                raise ValueError(f"{n} vibration: “curve” must be null or 16 whole numbers from 0 to 100")
            found["vibration"][n] = {
                **{k: whole(group, k, *lim, n + " vibration") for k, lim in PATTERN.items()},
                "curve": curve,
            }
    if "detection" in want:
        group = section(want["detection"], "detection")
        found["detection"] = {k: whole(group, k, *lim, "detection") for k, lim in DETECT.items()}
    if "direction" in want:
        v = [section(want["direction"], "direction").get(k) for k in ("front", "up")]
        if not all(
            isinstance(a, list)
            and len(a) == 3
            and all(type(x) in (int, float) and abs(x) <= 2 for x in a)
            and dot(a, a) > 0.25
            for a in v
        ):
            raise ValueError("direction: “front” and “up” must each be 3 numbers, about 1 long")
        front, up = map(unit, v)
        if abs(dot(front, up)) > 0.1:
            raise ValueError("direction: “front” and “up” must be at a right angle")
        found["direction"] = {"front": front, "up": up}
    if not found:
        raise ValueError("There are no settings in this file")
    return found


def recommended():
    """Read again each time, so that changes to the file count at once."""
    try:
        want = json.loads(RECOMMENDED.read_text(encoding="utf-8"))
        check_settings(want)
        return want
    except OSError:
        return {"error": f"{RECOMMENDED.name} cannot be read"}
    except ValueError as e:  # also what json raises
        return {"error": f"{RECOMMENDED.name}: {e}"}


def load_settings(want):
    """Sends the settings of a file to the board. Nothing is sent if any of them is wrong."""
    try:
        found = check_settings(want)
    except ValueError as e:
        return {"error": f"{e}. Nothing was changed."}
    if state["serial"] is None:
        return {"error": "Not connected"}
    if state["curves"] is None or state["detect"] is None:
        return {"error": OLD}
    steps = [(n + " vibration", set_pattern, {"which": n, **p}) for n, p in found.get("vibration", {}).items()]
    if "detection" in found:
        steps.append(("when to buzz", set_detect, found["detection"]))
    if "direction" in found:
        front, up = found["direction"]["front"], found["direction"]["up"]
        steps.append(
            (
                "direction",
                lambda c: send_axes(state["serial"], c, front),
                "axes " + " ".join(str(round(1000 * v)) for v in front + up),
            )
        )
    done = []
    for name, action, value in steps:
        answer = action(value) if state["serial"] is not None else {"error": "Not connected"}
        if "error" in answer:
            return {"error": f"Stopped at {name}: {answer['error']} Already saved: {', '.join(done) or 'nothing'}."}
        done.append(name)
    return {"ok": True, "saved": done}


def summarise(rec):
    pts = [r for r in rec if r[2] is not None]
    ev = [r[5].split()[0] for r in rec if r[5]]
    out = {"samples": len(pts), "buzz": ev.count("BUZZ"), "problems": len(ev) - ev.count("BUZZ")}
    if pts:
        out["seconds"] = round(rec[-1][1] - rec[0][1], 1)
        lim = [(min(r[i] for r in pts), max(r[i] for r in pts)) for i in (2, 3, 4)]
        out["range"] = dict(zip("XYZ", lim))
        cx, cy = sum(lim[0]) / 2, sum(lim[1]) / 2
        # turning is only meaningful if the circle is much larger than the noise
        if min(lim[0][1] - lim[0][0], lim[1][1] - lim[1][0]) > 100:
            a = [math.atan2(r[3] - cy, r[2] - cx) for r in pts]
            turn = sum((q - p + math.pi) % (2 * math.pi) - math.pi for p, q in zip(a, a[1:]))
            out["turns"] = round(abs(turn) / (2 * math.pi), 1)
        else:
            out["turns"] = 0
    return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, kind="application/json"):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            return self.send((PAGE / "index.html").read_text(encoding="utf-8"), "text/html")
        if u.path == "/board.js":
            return self.send(Path(__file__).with_name("server.js").read_text(encoding="utf-8"), "text/javascript")
        if u.path == "/settings":
            return self.send(export_settings())
        if u.path == "/recommended":
            return self.send(recommended())
        if u.path == "/devices":
            return self.send(devices())
        if u.path != "/data":
            return self.send_error(404)
        since = int(parse_qs(u.query).get("since", ["0"])[0])
        with lock:
            new = [r for r in rows if r[0] > since]
            rec = state["rec"] is not None
            elapsed = time.time() - state["rec_t0"] if rec else 0
        self.send(
            {
                "rows": new,
                "status": state["status"],
                "recording": rec,
                "elapsed": elapsed,
                "note": state["note"],
                "reply": state["reply"],
                "port": state["port"],
                "want": state["want"],
                "front": state["front"],
                "side": state["side"],
                "calibrating": time.time() - state["calibrating"] < 5,
                "detect": state["detect"],
                "arrow": state["arrow"],
                "patterns": state["patterns"],
                "curves": state["curves"],
                "updating": state["update"],
                "progress": state["progress"],
            }
        )

    def do_POST(self):
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).netloc != self.headers.get("Host"):
            return self.send_error(403)
        if state["update"]:
            return self.send({"error": "The board is being updated"})
        if self.path == "/update":
            if state["serial"] is None:
                return self.send({"error": "Not connected"})
            state["update"], state["progress"] = True, "Asking the board to get ready…"
            return self.send({"ok": True})
        if self.path in ("/connect", "/disconnect"):
            if self.path == "/connect":
                size = min(int(self.headers.get("Content-Length") or 0), 100)
                port = self.rfile.read(size).decode("ascii", "ignore")
                if port not in [d["port"] for d in devices()]:
                    return self.send({"error": "This device is no longer available"})
                state["port"], state["note"] = port, ""
                state["front"] = state["side"] = state["patterns"] = state["curves"] = None
                state["detect"] = state["arrow"] = None
            state["want"] = self.path == "/connect"
            state["status"] = "connecting" if state["want"] else "disconnected"
            state["gen"] += 1
            return self.send({"ok": True})
        if self.path == "/command":
            port = state["serial"]
            if port is None:
                return self.send({"error": "Arduino disconnected"})
            size = min(int(self.headers.get("Content-Length") or 0), 62)
            text = self.rfile.read(size).decode("ascii", "ignore")
            try:
                port.write(re.sub(r"[^ -~]", " ", text).encode() + b"\n")
            except (serial.SerialException, OSError):
                return self.send({"error": "Arduino disconnected"})
            return self.send({"ok": True})
        setter = {"/pattern": set_pattern, "/detect": set_detect, "/axes": set_axes, "/settings": load_settings}.get(
            self.path
        )
        if setter:
            size = min(int(self.headers.get("Content-Length") or 0), 20000)
            try:
                want = json.loads(self.rfile.read(size))
            except (ValueError, RecursionError):
                want = None
            return self.send(setter(want))
        if self.path == "/learn":
            size = min(int(self.headers.get("Content-Length") or 0), 10)
            which = self.rfile.read(size).decode("ascii", "ignore")
            return self.send(learn(which) if which in ("north", "turn") else {"error": "Unknown step"})
        if self.path == "/start":
            with lock:
                if state["rec"] is None:
                    state["rec"], state["rec_t0"] = [], time.time()
            return self.send({"ok": True})
        if self.path == "/stop":
            with lock:
                rec, state["rec"] = state["rec"], None
            if not rec:
                return self.send({"error": "Nothing was recorded"})
            OUT.mkdir(exist_ok=True)
            f = OUT / time.strftime("rec_%Y%m%d_%H%M%S.csv")
            with f.open("w", newline="") as h:
                w = csv.writer(h)
                w.writerow(["seconds", "x", "y", "z", "event"])
                w.writerows([round(r[1] - rec[0][1], 3), *r[2:]] for r in rec)
            return self.send({"file": "recordings/" + f.name, **summarise(rec)})
        self.send_error(404)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", WEB), Handler)
    threading.Thread(target=reader, daemon=True).start()
    print(f"Open http://localhost:{WEB}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
