#!/usr/bin/env python3
"""Live view and recorder for the compass sensor (needs pyserial).
Run: python3 live_view.py [port]    then open http://localhost:8765
port: a USB port such as /dev/ttyUSB0, or the address of a paired Bluetooth module.
Without it, choose the device on the page.
Recordings are saved as CSV files in recordings/.
recommended_settings.json holds the recommended settings, in the format the page exports."""
import csv, glob, json, math, re, socket, statistics, subprocess, sys, threading, time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import serial
import board_update

WEB = 8765
PROJECT = Path(__file__).resolve().parent.parent
FIRMWARE = PROJECT / "firmware" / "firmware_nano.hex"
RECOMMENDED = Path(__file__).resolve().parent / "recommended_settings.json"
OUT = PROJECT / "recordings"
LINE = re.compile(r"X: (-?\d+) Y: (-?\d+) Z: (-?\d+)(?: A: (-?\d+))?")
lock = threading.Lock()
rows = deque(maxlen=3000)   # (n, t, x, y, z, event)
state = {"n": 0, "status": "connecting", "rec": None, "rec_t0": 0, "note": "", "serial": None,
         "reply": [0, ""],   # last answer to a command, with a counter
         "port": sys.argv[1] if len(sys.argv) > 1 else "", "want": len(sys.argv) > 1,
         "front": None,      # forward direction in sensor axes, as reported by the Arduino
         "side": None,       # the same for the wearer's right
         "patterns": None,   # north and south: {"ms", "strength", "count", "curve"}
         "curves": None,     # None until the board says it has them
         "detect": None,     # when to buzz, in the order of DETECT
         "arrow": None,      # the board's virtual arrow, degrees
         "shown": 0,         # how many times the board has sent its settings
         "calibrating": 0,   # when the Arduino last said it was calibrating
         "update": False, "progress": "",   # sending a new program to the board
         "gen": 0}           # changes whenever the user connects, disconnects or switches
T0 = time.time()
# Settings of the hills (see main.cpp), with their limits
DETECT = {"north_width": (10, 80), "north_height": (5, 80), "south_width": (10, 80), "south_height": (5, 80),
          "speed": (1, 25), "smoothing": (1, 10), "away": (0, 90), "pause": (0, 10000), "tilt": (0, 60), "early": (0, 20)}
ALIVE = 30   # seconds: the board switches its Bluetooth pin off after 2 minutes without a command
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
        return subprocess.run(["bluetoothctl", *args], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=4).stdout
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
                    s.write(HELLO)   # needed over Bluetooth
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
        state["progress"] = (f"✓ Updated: {sent} of {len(image) // board_update.PAGE} blocks had to be sent"
                             if sent else "✓ Already up to date")
        time.sleep(1.5)     # the program starts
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
        s.write(HELLO)   # lost if the Arduino was still starting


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
        return None, None, "The box seems to have turned flat, like a compass. Roll it sideways instead, still pointing north."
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


ROLL = 12   # seconds of rolling, after 1 s held still
TURN = 20   # seconds for a full turn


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
            p = state["patterns"][event[5:]]    # the motor disturbs the sensor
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
    for k in ("north", "south"):    # the board does the same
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
        while time.time() < end:    # the curves come on the next line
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
    return {"format": FORMAT, "version": 1, "exported": time.strftime("%Y-%m-%d %H:%M:%S"),
            "vibration": {n: {**state["patterns"][n], "curve": state["curves"][n]} for n in ("north", "south")},
            "detection": state["detect"],
            "direction": {"front": state["front"],
                          "up": [round(v, 3) + 0.0 for v in unit(cross(state["side"], state["front"]))]}}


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
            if curve is not None and not (isinstance(curve, list) and len(curve) == 16
                                          and all(type(v) is int and 0 <= v <= 100 for v in curve)):
                raise ValueError(f"{n} vibration: “curve” must be null or 16 whole numbers from 0 to 100")
            found["vibration"][n] = {**{k: whole(group, k, *lim, n + " vibration") for k, lim in PATTERN.items()},
                                     "curve": curve}
    if "detection" in want:
        group = section(want["detection"], "detection")
        found["detection"] = {k: whole(group, k, *lim, "detection") for k, lim in DETECT.items()}
    if "direction" in want:
        v = [section(want["direction"], "direction").get(k) for k in ("front", "up")]
        if not all(isinstance(a, list) and len(a) == 3 and all(type(x) in (int, float) and abs(x) <= 2 for x in a)
                   and dot(a, a) > 0.25 for a in v):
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
    except ValueError as e:     # also what json raises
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
        steps.append(("direction", lambda c: send_axes(state["serial"], c, front),
                      "axes " + " ".join(str(round(1000 * v)) for v in front + up)))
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
    out = {"samples": len(pts), "buzz": ev.count("BUZZ"),
           "problems": len(ev) - ev.count("BUZZ")}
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
            start = recommended().get("detection") or {k: low for k, (low, _) in DETECT.items()}
            return self.send(PAGE.replace("__DETECT__", json.dumps(start)), "text/html")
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
        self.send({"rows": new, "status": state["status"], "recording": rec, "elapsed": elapsed,
                   "note": state["note"], "reply": state["reply"], "port": state["port"], "want": state["want"],
                   "front": state["front"], "side": state["side"],
                   "calibrating": time.time() - state["calibrating"] < 5,
                   "detect": state["detect"], "arrow": state["arrow"],
                   "patterns": state["patterns"], "curves": state["curves"], "updating": state["update"], "progress": state["progress"]})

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
        setter = {"/pattern": set_pattern, "/detect": set_detect, "/axes": set_axes, "/settings": load_settings}.get(self.path)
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


PAGE = r"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>Compass live view</title>
<meta name="viewport" content="width=device-width">
<style>
:root{color-scheme:light dark;--page:#f9f9f9;--card:#fff;--ink:#191919;--ink2:#666;--grid:#e7e7e7;--axis:#c2c2c2;--x:#257de0;--y:#f47230;--z:#00b894;--rec:#dc3c3d}
@media(prefers-color-scheme:dark){:root{--page:#0b0b0b;--card:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--axis:#474747;--x:#338ced;--y:#e76624;--z:#00a888}}
*{box-sizing:border-box}body{margin:0;padding:20px;background:var(--page);color:var(--ink);font:15px system-ui,sans-serif}
main{max-width:1150px;margin:auto;display:grid;gap:14px;grid-template-columns:minmax(0,2fr) minmax(0,1fr)}
.card{background:var(--card);border:1px solid var(--grid);border-radius:10px;padding:14px}.wide{grid-column:1/-1}
h1{font-size:20px;margin:0}h2{font-size:15px;margin:0 0 8px}small,.dim{color:var(--ink2)}
[hidden]{display:none!important}.row{display:flex;gap:22px;align-items:center;flex-wrap:wrap}.num b{display:block;font-size:32px;font-variant-numeric:tabular-nums;min-width:105px}
i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px}
button{font:600 17px system-ui;padding:12px 22px;border-radius:8px;border:0;background:var(--rec);color:#fff;cursor:pointer}
#buzz{padding:8px 16px;border-radius:8px;border:2px solid var(--axis);color:var(--ink2);font-weight:700}#buzz.on{background:var(--ink);color:var(--card)}
figure{margin:0;text-align:center}figcaption{font-size:13px;color:var(--ink2)}.dial{width:120px;height:120px}.pats{display:grid;gap:14px 30px;grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}.pat label{display:grid;grid-template-columns:75px 1fr 112px;gap:10px;align-items:center;margin:8px 0}.pat label.tick{display:flex}
.pat label>span{white-space:nowrap}#hand input{width:75px;padding:7px}#hills{width:100%;height:auto;display:block}.pat .help{color:var(--ink2);font-size:13px;margin:-4px 0 10px 85px}.pat.wideLabel label{grid-template-columns:120px 1fr 112px}.pat.wideLabel .help{margin-left:130px}.pat input[type=number]{width:80px;padding:7px}.pat input[type=range]{width:100%;padding:0;accent-color:var(--x)}.pat svg{width:100%;height:auto;touch-action:none;cursor:crosshair;display:block}.small{font-size:14px;padding:7px 12px}.pat h2{margin-top:4px}[hidden]{display:none!important}
canvas{width:100%;display:block}#strip{height:340px}#xy{height:340px}
progress{width:200px;height:12px}
@media(max-width:800px){main{grid-template-columns:1fr}}
select{font:15px system-ui;padding:11px;border-radius:8px;border:2px solid var(--axis);background:var(--card);color:var(--ink);max-width:100%}button:disabled{opacity:.45;cursor:default}
input{font:16px ui-monospace,monospace;padding:11px;border-radius:8px;border:2px solid var(--axis);background:var(--card);color:var(--ink)}.alt{background:var(--card);color:var(--ink);border:2px solid var(--axis)}
</style><main>
<div class="card wide row"><h1>Compass live view</h1><span id="status" role="status">connecting</span></div>
<div class="card wide row"><label>Device <select id="dev"></select></label><button id="scan" class="alt">Refresh list</button><button id="con" class="alt">Connect</button><button id="dis" class="alt">Disconnect</button><span id="devmsg" role="status"></span></div>
<div class="card wide row"><figure><svg class="dial" viewBox="-60 -60 120 120" aria-hidden="true"><circle r="56" fill="none" stroke="var(--axis)" stroke-width="2"/><g font-size="13" font-weight="700" text-anchor="middle" class="rose"></g><path id="needle" d="M0 -36 L9 6 L0 0 L-9 6 Z" fill="var(--ink)"/></svg><figcaption>North fixed</figcaption></figure>
<figure><svg class="dial" viewBox="-60 -60 120 120" aria-hidden="true"><circle r="56" fill="none" stroke="var(--axis)" stroke-width="2"/><g id="rose" font-size="13" font-weight="700" text-anchor="middle" class="rose"></g><path d="M0 -36 L9 6 L0 0 L-9 6 Z" fill="var(--ink)"/></svg><figcaption>You fixed</figcaption></figure>
<div class="num">You are facing<b id="az">–</b></div><span id="azmsg" class="dim"></span></div>
<div class="card wide"><h2>Vibration <small>one buzz each time you turn to face north or south</small></h2><div class="pats" id="pats"></div></div>
<div class="card wide row">
<div class="num"><i style="background:var(--x)"></i>X<b id="vx">–</b></div><div class="num"><i style="background:var(--y)"></i>Y<b id="vy">–</b></div><div class="num"><i style="background:var(--z)"></i>Z<b id="vz">–</b></div>
<div class="num">Field (gauss)<b id="vf">–</b></div><div id="buzz">BUZZ</div></div>
<div class="card wide row"><button id="cal" class="alt">Recalibrate</button><form id="cmd"><input id="line" maxlength="62" aria-label="Command" placeholder="north 800 100 1"> <button id="send" class="alt">Send</button></form><span id="note" role="status"></span></div>
<div class="card wide"><h2>When to buzz <small>the arrow is pulled towards where you face, and buzzes when it gets over a hill</small></h2>
<svg id="hills" viewBox="0 0 1000 190" role="img" aria-label="Hills at north and south with the arrow"></svg>
<p class="dim" id="frozen" role="status" style="margin:0 0 10px;min-height:1.4em"></p><div class="pats" id="det"></div><div class="row" style="gap:10px;margin-top:10px"><button class="alt small" id="dsave">Save</button><button class="alt small" id="dreset">Recommended values</button><span id="dmsg" role="status"></span></div></div>
<div class="card wide"><h2>Set the direction <small>after moving the box on your belt, or recalibrating</small></h2>
<div class="row"><button id="fn" class="alt">1. I'm facing north</button><button id="fs" class="alt">2. Turn 360°</button><span>Forward: <b id="front">–</b> &nbsp; Up: <b id="up">–</b></span></div>
<p id="facemsg" role="status" style="margin:10px 0 0">Step 1 finds which side of the box is the front: hold it as worn, facing roughly north, then roll it one full turn around the north direction. Step 2 finds exactly where up is: wear the box and turn once on the spot.</p>
<div id="flipped" class="row" style="margin-top:10px" hidden><span>⚠ The box is upside down compared with “Up”, so east and west are swapped. If this is how you wear it:</span> <button class="alt small" id="flip">Swap up and down</button></div>
<details style="margin-top:10px"><summary>Set it by hand</summary><div class="row" id="hand" style="margin-top:10px;gap:14px"><label>Forward <select id="hf"></select></label><label>Up <select id="hu"></select></label><label>Top leans forward <input type="number" id="ha" min="-45" max="45" value="0"> °</label><label>Top leans right <input type="number" id="hb" min="-45" max="45" value="0"> °</label><button class="alt small" id="hs">Save</button><span id="hmsg" role="status"></span></div><p class="dim" style="margin:8px 0 0">Forward and up are directions printed on the sensor. Use negative numbers for leaning back or left.</p></details></div>

<div class="card wide row"><button id="btn">● Start recording</button><progress id="bar" max="45" value="0"></progress><span id="time">Target: 45 s, 3 or 4 slow full circles, sensor flat</span></div>
<div class="card"><h2>Last 20 seconds <small id="tip"></small></h2><canvas id="strip"></canvas></div>
<div class="card"><h2>X against Y <small>should draw a ring</small></h2><canvas id="xy"></canvas></div>
<div class="card wide" id="result"><span class="dim">The result appears here when you stop recording.</span></div>
<div class="card wide"><h2>Settings file <small>vibrations, when to buzz, and direction</small></h2>
<div class="row" style="gap:10px"><button class="alt small" id="sexport">Export to a file</button><button class="alt small" id="simport">Load from a file…</button><button class="alt small" id="srec">Load recommended settings</button><input type="file" id="sfile" accept=".json,application/json" aria-label="Settings file" hidden><span id="smsg" role="status"></span></div>
<p class="dim" style="margin:8px 0 0">Export takes what is saved on the board. Loading saves to the board at once. The recommended settings come from recommended_settings.json, next to live_view.py: replace it with an exported file to make your own settings the recommended ones.</p></div>
<div class="card wide row"><button id="upd" class="alt">Update the board</button><span id="updmsg" role="status">Sends the latest version of the program over the current connection.</span></div>
</main><script>
const $=i=>document.getElementById(i),css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
let D=[],since=0,recording=false,hover=null,buzzUntil=0,ring=[],busy=false,reply=[0,""],current="",up=false,last=null;
function ctx(c){const r=devicePixelRatio||1,w=c.clientWidth,h=c.clientHeight;if(c.width!=w*r||c.height!=h*r){c.width=w*r;c.height=h*r}
 const g=c.getContext('2d');g.setTransform(r,0,0,r,0,0);g.clearRect(0,0,w,h);g.font='12px system-ui';return[g,w,h]}
function step(span){const p=10**Math.floor(Math.log10(span/4));return[1,2,5,10].map(k=>k*p).find(s=>span/s<=5)}
function strip(){const[g,w,h]=ctx($('strip')),L=52,R=24,T=8,B=24;if(!D.length)return;
 const t1=D[D.length-1][1],t0=t1-20,P=D.filter(r=>r[1]>=t0);const v=P.filter(r=>r[2]!==null).flatMap(r=>[r[2],r[3],r[4]]).concat(0);
 let lo=Math.min(...v),hi=Math.max(...v);const pad=Math.max(50,(hi-lo)*.08);lo-=pad;hi+=pad;
 const X=t=>L+(t-t0)/20*(w-L-R),Y=q=>T+(hi-q)/(hi-lo)*(h-T-B);const s=step(hi-lo);g.lineWidth=1;g.fillStyle=css('--ink2');
 for(let q=Math.ceil(lo/s)*s;q<=hi;q+=s){g.strokeStyle=css(Math.abs(q)<1e-6?'--ink2':'--grid');g.beginPath();g.moveTo(L,Y(q));g.lineTo(w-R,Y(q));g.stroke();g.textAlign='right';g.fillText(Math.round(q),L-6,Y(q)+4)}
 g.textAlign='center';for(let k=0;k<=20;k+=5)g.fillText(k==20?'now':'-'+(20-k)+' s',X(t0+k),h-6);
 g.strokeStyle=css('--axis');for(const r of P)if(r[5].startsWith('BUZZ')){g.setLineDash([4,4]);g.beginPath();g.moveTo(X(r[1]),T);g.lineTo(X(r[1]),h-B);g.stroke();g.setLineDash([])}
 g.lineWidth=2;g.textAlign='left';[['--x',2,'X'],['--y',3,'Y'],['--z',4,'Z']].forEach(([c,i,n])=>{g.strokeStyle=css(c);g.beginPath();let up=true,last;
  for(const r of P){if(r[2]===null){if(!r[5].startsWith('BUZZ'))up=true;continue}up?g.moveTo(X(r[1]),Y(r[i])):g.lineTo(X(r[1]),Y(r[i]));up=false;last=r}g.stroke();if(last){g.fillStyle=css('--ink');g.fillText(n,w-R+6,Y(last[i])+4)}});
 if(hover!==null){const t=t0+(hover-L)/(w-L-R)*20;const q=P.filter(r=>r[2]!==null);if(q.length){const r=q.reduce((a,b)=>Math.abs(b[1]-t)<Math.abs(a[1]-t)?b:a);g.lineWidth=1;g.strokeStyle=css('--ink2');g.beginPath();g.moveTo(X(r[1]),T);g.lineTo(X(r[1]),h-B);g.stroke();$('tip').textContent=`X ${r[2]}  Y ${r[3]}  Z ${r[4]}`}}
 else $('tip').textContent='dashed line = buzz'}
function xy(){const[g,w,h]=ctx($('xy')),P=(ring.length?ring:D.filter(r=>r[2]!==null));if(!P.length)return;
 const m=Math.max(300,...P.map(r=>Math.max(Math.abs(r[2]),Math.abs(r[3]))))*1.1,k=(Math.min(w,h)/2-14)/m,X=q=>w/2+q*k,Y=q=>h/2-q*k;
 g.strokeStyle=css('--axis');g.beginPath();g.moveTo(X(-m),Y(0));g.lineTo(X(m),Y(0));g.moveTo(X(0),Y(-m));g.lineTo(X(0),Y(m));g.stroke();
 g.fillStyle=css('--ink2');g.textAlign='right';g.fillText('X +'+Math.round(m),X(m),Y(0)-6);g.textAlign='left';g.fillText('Y +'+Math.round(m),X(0)+6,Y(m)+10);
 g.strokeStyle=css('--x');g.lineWidth=2;g.beginPath();P.forEach((r,i)=>i?g.lineTo(X(r[2]),Y(r[3])):g.moveTo(X(r[2]),Y(r[3])));g.stroke();
 const r=P[P.length-1];g.fillStyle=css('--ink');g.beginPath();g.arc(X(r[2]),Y(r[3]),5,0,7);g.fill()}
async function poll(){try{const j=last=await(await fetch('/data?since='+since)).json();
 for(const r of j.rows){since=r[0];D.push(r);if(r[5].startsWith('BUZZ'))buzzUntil=Date.now()+500;if(j.recording&&r[2]!==null)ring.push(r)}
 if(D.length>1500)D.splice(0,D.length-1500);
 if(j.progress)$('updmsg').textContent=j.progress;$('upd').disabled=j.updating||!j.want;patterns(j);detect(j);hand(j);azimuth(j);{const m=measured(j,Math.ceil((j.detect?j.detect.smoothing:2)/2));hills(m&&m.a,j.arrow)}frozen(j);reply=j.reply;$('front').textContent=axisName(j.front);$('up').textContent=axisName(j.front&&j.side&&crossed(j.side,j.front));current=j.port;up=j.want;$('con').textContent=up&&$('dev').value==current?'Reconnect':'Connect';$('con').disabled=!$('dev').value;$('dis').disabled=!up;
 $('status').textContent=j.status=='ok'?'✓ Receiving data':'⚠ '+j.status;recording=j.recording;$('note').textContent=j.note;
 if(!busy)$('btn').textContent=recording?'■ Stop recording':'● Start recording';
 if(recording){$('bar').value=j.elapsed;$('time').textContent=j.elapsed.toFixed(0)+' s'+(j.elapsed<45?' of 45 s, keep turning':': enough, you can stop')}
 const l=D.findLast(r=>r[2]!==null);if(l){$('vx').textContent=l[2];$('vy').textContent=l[3];$('vz').textContent=l[4];$('vf').textContent=(Math.hypot(l[2],l[3],l[4])/3000).toFixed(2)}
 $('buzz').className=Date.now()<buzzUntil?'on':'';strip();xy()}catch(e){$('status').textContent='⚠ live_view.py is not running'}setTimeout(poll,100)}
$('btn').onclick=async()=>{busy=true;try{if(!recording){ring=[];await fetch('/start',{method:'POST'});$('result').textContent='Recording…'}
 else{const s=await(await fetch('/stop',{method:'POST'})).json();const o=$('result');o.textContent='';const add=t=>{const p=document.createElement('div');p.textContent=t;o.append(p)};
 if(s.error)add(s.error);else{add('Saved: '+s.file);add(`${s.seconds??0} s, ${s.samples} samples, about ${s.turns??0} turns, ${s.buzz} buzzes, ${s.problems} dropout messages`);if(s.range)for(const a in s.range)add(`${a}: ${s.range[a][0]} to ${s.range[a][1]}`)}$('time').textContent='Stopped'}}finally{busy=false}};
const post=async(u,b)=>(await fetch(u,{method:'POST',body:b})).json(),send=t=>post('/command',t),wait=ms=>new Promise(r=>setTimeout(r,ms));
async function list(){$('scan').disabled=true;try{const keep=$('dev').value,L=await(await fetch('/devices')).json();$('dev').replaceChildren(...L.map(d=>new Option(d.name,d.port)));
 const pick=[keep,current].find(p=>p&&L.some(d=>d.port==p));if(pick)$('dev').value=pick;$('devmsg').textContent=L.length?'':'No device found: plug in the USB, or pair the module in the Bluetooth settings'}finally{$('scan').disabled=false}}
$('upd').onclick=async()=>{const a=await post('/update');if(a.error)$('updmsg').textContent='⚠ '+a.error};$('scan').onclick=list;$('dis').onclick=()=>post('/disconnect');
$('con').onclick=async()=>{const p=$('dev').value;if(p!=current){D=[];ring=[]}$('devmsg').textContent=(await post('/connect',p)).error||''};
const crossed=(u,v)=>[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
function axisName(f){if(!f)return'–';const i=[0,1,2].reduce((a,b)=>Math.abs(f[b])>Math.abs(f[a])?b:a),lean=Math.round(Math.acos(Math.min(1,Math.abs(f[i])/Math.hypot(...f)))*180/Math.PI);return(f[i]>0?'+':'−')+'XYZ'[i]+(lean?`, leaning ${lean}°`:'')}
async function learn(step){const m=$('facemsg'),count=async(n,text)=>{for(let k=n;k>0;k--){m.textContent=text+k;await wait(1000)}};$('fn').disabled=$('fs').disabled=true;try{
 if(step=='north'){await count(5,'Hold the box as worn, facing north, and keep still: ');m.textContent='Keep still…';await wait(1200);await count(12,'Now roll it sideways a full turn, still pointing north: ')}
 else{await count(5,'Wear the box and stand upright. The turn starts in: ');await count(20,'Turn slowly on the spot, one full turn, upright: ')}
 const a=await post('/learn',step);m.textContent=a.error?'⚠ '+a.error:step=='north'?'✓ Front saved. Now put the box on and do step 2, to find exactly where up is.':'✓ Saved. The compass now takes the lean of the box into account.'}
 catch(e){m.textContent='⚠ live_view.py is not running'}finally{$('fn').disabled=$('fs').disabled=false}}
const AXES=['+X','-X','+Y','-Y','+Z','-Z'];for(const k of['hf','hu'])$(k).replaceChildren(...AXES.map(a=>new Option(a.replace('-','−'),a)));
let handDirty=false,handSeen='';for(const k of['hf','hu','ha','hb'])$(k).oninput=()=>{handDirty=true;$('hmsg').textContent='Not saved yet'};
const dotp=(u,v)=>u[0]*v[0]+u[1]*v[1]+u[2]*v[2],near=v=>{const i=[0,1,2].reduce((a,b)=>Math.abs(v[b])>Math.abs(v[a])?b:a);return[0,1,2].map(k=>k==i?Math.sign(v[i]):0)},nameOf=v=>{const i=v.findIndex(x=>x);return(v[i]>0?'+':'-')+'XYZ'[i]};
function hand(j){if(!j.front||!j.side||handDirty)return;const s=JSON.stringify([j.front,j.side]);if(s==handSeen)return;handSeen=s;const u=crossed(j.side,j.front),f0=near(j.front),u0=near(u),r0=crossed(f0,u0),d=x=>Math.round(-Math.atan(x)*180/Math.PI)||0;
 $('hf').value=nameOf(f0);$('hu').value=nameOf(u0);$('ha').value=d(dotp(u,f0)/dotp(u,u0));$('hb').value=d(dotp(u,r0)/dotp(u,u0))}
$('hs').onclick=async()=>{const m=$('hmsg');m.textContent='Saving…';try{const a=await post('/axes',JSON.stringify({front:$('hf').value,up:$('hu').value,forward:$('ha').value,right:$('hb').value}));if(a.error)m.textContent='⚠ '+a.error;else{handDirty=false;m.textContent='✓ Saved on the board'}}catch(e){m.textContent='⚠ live_view.py is not running'}};
let dv=__DETECT__,ddirty=false,dseen='',dbusy=false;
const DF=[['North hill',[['north_width','Width',10,80,'°','From the top to the foot. A wide hill starts holding the arrow back earlier.'],['north_height','Height',5,80,'°','How hard it is to climb. Higher: steadier, but it buzzes later.']]],
['South hill',[['south_width','Width',10,80,'°',''],['south_height','Height',5,80,'°','']]],
['Arrow',[['speed','Speed',1,25,'/s','How fast the arrow follows you. Faster: less delay.'],['smoothing','Smoothing',1,10,'','Readings averaged, 25 ms each. More: calmer, but slower.'],['early','Buzz early',0,20,'°','Helps the arrow over the top when you arrive, to make up for the climb and the delay. If it buzzes past north, raise it.']]],
['Extra rules',[['away','Turn away',0,90,'°','Turn this far away before the same buzz can come again. Also stops buzzes while the box rolls. 0 = hills only.'],['pause','Pause',0,10000,'ms','No new buzz for this long after one.'],['tilt','Tilt limit',0,60,'°','The arrow freezes while the box is tilted more than this. 0 = never.']]]];
for(const[title,fields]of DF){const d=document.createElement('div');d.className='pat wideLabel';d.innerHTML=`<h2>${title}</h2>`+fields.map(([k,n,lo,hi,unit,help])=>`<label>${n}<input type="range" min="${lo}" max="${hi}" step="${k=='pause'?100:1}" data-d="${k}" aria-label="${title} ${n}"><span><input type="number" min="${lo}" max="${hi}" data-d="${k}" aria-label="${title} ${n}, number"> ${unit}</span></label>${help?`<div class="help">${help}</div>`:''}`).join('')+(title.includes('hill')?`<div class="help" id="trig_${title.split(' ')[0].toLowerCase()}"></div>`:'');$('det').append(d)}
const dins=[...document.querySelectorAll('[data-d]')];
// slowest turn that gets over: the largest pull the hill can resist, measured from the top
const trigger=(w,h)=>{const q=w/(h*Math.PI);if(q>=1)return 0;const x=Math.acos(q);return h*Math.sin(x)-w/Math.PI*x};
function ddraw(){for(const e of dins)if(document.activeElement!=e||e.type=='range')e.value=dv[e.dataset.d];for(const n of['north','south']){const w=dv[n+'_width'],h=Math.max(dv[n+'_height'],Math.ceil(w*.4-1e-6));$('trig_'+n).textContent=(g=>`Turning very slowly, it buzzes about ${Math.abs(g)}° ${g<0?'before':'past'} ${n}. The faster you turn, the later it comes.`)(Math.round(trigger(w,h)-dv.early)||0)+(h>dv[n+'_height']?` Height will be raised to ${h}°, the minimum for this width.`:'')}$('dsave').disabled=dbusy}
for(const e of dins){e.oninput=()=>{if(e.value==='')return;dv[e.dataset.d]=Math.min(+e.max,Math.round(+e.value));ddirty=true;$('dmsg').textContent='Not saved yet';ddraw()};e.onchange=()=>{const k=e.dataset.d;dv[k]=Math.min(+e.max,Math.max(+e.min,dv[k]));e.value=dv[k];ddraw()}}
$('dreset').onclick=async()=>{const m=$('dmsg');try{const a=await(await fetch('/recommended')).json();if(a.error||!a.detection){m.textContent='⚠ '+(a.error||'recommended_settings.json has no “detection”');return}dv={...a.detection};ddirty=true;m.textContent='Not saved yet';ddraw()}catch(e){m.textContent='⚠ live_view.py is not running'}};
$('sexport').onclick=async()=>{const m=$('smsg');try{const a=await(await fetch('/settings')).json();if(a.error){m.textContent='⚠ '+a.error;return}
 const l=document.createElement('a'),d=a.exported.replace(/[^0-9]/g,'');l.href=URL.createObjectURL(new Blob([JSON.stringify(a,null,2)+'\n'],{type:'application/json'}));l.download=`compass_settings_${d.slice(0,8)}_${d.slice(8)}.json`;l.click();setTimeout(()=>URL.revokeObjectURL(l.href),10000);
 m.textContent='✓ Exported as '+l.download+(ddirty||handDirty||Object.values(ED).some(e=>e.dirty)?', without the changes you have not saved':'')}catch(e){m.textContent='⚠ live_view.py is not running'}};
const loadSettings=async(a,name)=>{const m=$('smsg'),has=[['vibration','vibrations'],['detection','when to buzz'],['direction','direction']].filter(([k])=>a&&a[k]).map(x=>x[1]).join(', ');
 if(has&&!confirm(`Replace these settings on the board with ${name}?\n\n${has}`)){m.textContent='Nothing was changed';return}
 const bs=['sexport','simport','srec'].map($);bs.forEach(b=>b.disabled=true);m.textContent='Saving…';try{const s=await post('/settings',JSON.stringify(a));if(s.error)m.textContent='⚠ '+s.error;else{
  if(a.vibration)for(const e of Object.values(ED)){e.dirty=false;e.seen='';e.say('')}if(a.detection){ddirty=false;dseen='';$('dmsg').textContent=''}if(a.direction){handDirty=false;handSeen='';$('hmsg').textContent=''}m.textContent='✓ Saved on the board: '+s.saved.join(', ')}}catch(e){m.textContent='⚠ live_view.py is not running'}finally{bs.forEach(b=>b.disabled=false)}};
$('simport').onclick=()=>$('sfile').click();
$('sfile').onchange=async()=>{const f=$('sfile').files[0];if(!f)return;let a;try{if(f.size>15000)throw 0;a=JSON.parse(await f.text())}catch(e){$('smsg').textContent='⚠ This is not a compass settings file. Nothing was changed.';return}finally{$('sfile').value=''}await loadSettings(a,f.name)};
$('srec').onclick=async()=>{let a;try{a=await(await fetch('/recommended')).json()}catch(e){$('smsg').textContent='⚠ live_view.py is not running';return}if(a.error){$('smsg').textContent='⚠ '+a.error;return}await loadSettings(a,'the recommended ones')};
$('dsave').onclick=async()=>{const m=$('dmsg');dbusy=true;ddraw();m.textContent='Saving…';const sent=JSON.stringify(dv);try{const a=await post('/detect',sent);if(a.error)m.textContent='⚠ '+a.error;else if(sent==JSON.stringify(dv)){ddirty=false;m.textContent='✓ Saved on the board'}}catch(e){m.textContent='⚠ live_view.py is not running'}finally{dbusy=false;ddraw()}};
function detect(j){if(j.detect&&j.detect.speed&&!ddirty&&!dbusy){const s=JSON.stringify(j.detect);if(s!=dseen){dseen=s;dv={...j.detect};ddraw()}}}
// same sum as on the board: upright, the field is 26 degrees away from vertical
function frozen(j){const r=D[D.length-1],lim=j.detect&&j.detect.tilt;let m='';if(j.status=='ok'&&!j.calibrating&&lim&&r&&r[2]!==null&&j.front&&j.side){const b=r.slice(2,5),t=Math.abs(Math.asin(Math.min(1,Math.hypot(dotp(b,j.front),dotp(b,j.side))/Math.hypot(...b)))*180/Math.PI-26);if(t>lim)m=`⚠ The arrow is frozen: the box seems tilted by ${Math.round(t)}°, or metal is close. The limit is ${lim}°.`}
 $('frozen').textContent=m}
// the picture runs from west (-90) to west (270), so that both hills are whole
function hills(az,arrow){const X=a=>20+((a+90)%360+360)%360/360*960,hOf=(d,w,h)=>Math.abs(d)<w?w*h*(1+Math.cos(Math.PI*d/w))/2:0,wrap=a=>((a+180)%360+360)%360-180;
 const H=a=>hOf(wrap(a),dv.north_width,dv.north_height)+hOf(wrap(a-180),dv.south_width,dv.south_height),top=Math.max(dv.north_width*dv.north_height,dv.south_width*dv.south_height),Y=a=>140-85*H(a)/top;let p='';
 for(let a=-90;a<=270;a+=2)p+=`${(20+(a+90)/360*960).toFixed(1)},${Y(a).toFixed(1)} `;
 let o=`<polygon points="20,150 ${p}980,150" fill="var(--x)" opacity=".14"/><polyline points="${p}" fill="none" stroke="var(--x)" stroke-width="2.5"/>`+[['W',-90],['N',0],['E',90],['S',180],['W',270]].map(([n,a])=>`<text x="${20+(a+90)/360*960}" y="175" text-anchor="middle" font-size="17" font-weight="700" fill="${n=='N'?'var(--rec)':'var(--ink2)'}">${n}</text>`).join('');
 if(az!==null)o+=`<line x1="${X(az)}" x2="${X(az)}" y1="24" y2="150" stroke="var(--ink2)" stroke-width="2" stroke-dasharray="5 5"/><text x="${Math.min(930,Math.max(70,X(az)))}" y="17" text-anchor="middle" font-size="15" fill="var(--ink2)">you face ${Math.round(az)%360}°</text>`;
 if(arrow!==null&&arrow!==undefined)o+=`<circle cx="${X(arrow)}" cy="${Y(arrow)-10}" r="10" fill="${Date.now()<buzzUntil?'var(--rec)':'var(--ink)'}"/>`;
 $('hills').innerHTML=o}
ddraw();
$('fn').onclick=()=>learn('north');$('fs').onclick=()=>learn('turn');
const POINTS=16,PRESET={Constant:i=>100,Rise:i=>30+70*i/15,Fade:i=>100-70*i/15,Bump:i=>30+70*Math.sin(Math.PI*i/15),Throb:i=>65+35*Math.cos(i*2*Math.PI/5)};
const ED={};for(const w of['north','south']){const d=document.createElement('div');d.className='pat';d.innerHTML=`<h2>${w=='north'?'North':'South'}</h2>
<label>Length<input type="range" min="50" max="3000" step="10" data-r="ms" aria-label="${w} length"><span><input type="number" min="50" max="3000" step="10" data-n="ms" aria-label="${w} length in milliseconds"> ms</span></label>
<label data-basic>Strength<input type="range" min="0" max="100" data-r="strength" aria-label="${w} strength"><span><input type="number" min="0" max="100" data-n="strength" aria-label="${w} strength in percent"> %</span></label>
<label>Repeats<input type="range" min="1" max="5" data-r="count" aria-label="${w} repeats"><span><input type="number" min="1" max="5" data-n="count" aria-label="${w} number of repeats"></span></label>
<label class="tick"><input type="checkbox" data-adv>Advanced: draw the strength over time</label>
<div data-curve hidden><svg viewBox="0 0 400 170" role="img" aria-label="${w} strength curve, drag to change"></svg>
<div class="row" style="gap:8px"><small>Drag across the graph, or start from:</small>${Object.keys(PRESET).map(k=>`<button class="alt small" data-p="${k}">${k}</button>`).join('')}</div></div>
<div class="row" style="gap:10px;margin-top:10px"><button class="alt small" data-save>Save</button><button class="alt small" data-try>Save and try</button><span data-msg role="status"></span></div>`;
 $('pats').append(d);const q=s=>d.querySelector(s),e=ED[w]={v:{ms:800,strength:100,count:1},curve:Array(POINTS).fill(100),adv:false,dirty:false,seen:'',busy:false};
 const svg=q('svg'),GX=i=>40+i*345/15,GY=v=>12+(100-v)*1.28;
 e.draw=()=>{for(const k of['ms','strength','count']){const n=q(`[data-n=${k}]`),r=q(`[data-r=${k}]`);if(document.activeElement!=n)n.value=e.v[k];r.value=e.v[k]}q('[data-adv]').checked=e.adv;q('[data-curve]').hidden=!e.adv;q('[data-basic]').hidden=e.adv;
  const pts=e.curve.map((v,i)=>GX(i)+','+GY(v)).join(' ');
  svg.innerHTML=[0,50,100].map(v=>`<line x1="40" x2="385" y1="${GY(v)}" y2="${GY(v)}" stroke="var(--grid)"/><text x="34" y="${GY(v)+4}" text-anchor="end" font-size="11" fill="var(--ink2)">${v}%</text>`).join('')+
   `<polygon points="${GX(0)},${GY(0)} ${pts} ${GX(15)},${GY(0)}" fill="var(--x)" opacity=".12"/><polyline points="${pts}" fill="none" stroke="var(--x)" stroke-width="2"/>`+e.curve.map((v,i)=>`<circle cx="${GX(i)}" cy="${GY(v)}" r="5" fill="var(--x)" stroke="var(--card)" stroke-width="2"/>`).join('')+
   [0,.5,1].map(f=>`<text x="${40+345*f}" y="162" text-anchor="${f==1?'end':f?'middle':'start'}" font-size="11" fill="var(--ink2)">${Math.round(e.v.ms*f)} ms</text>`).join('');
  q('[data-save]').disabled=q('[data-try]').disabled=e.busy};
 const say=e.say=m=>q('[data-msg]').textContent=m,touch=()=>{e.dirty=true;say('Not saved yet');e.draw()};
 for(const a of['r','n'])d.querySelectorAll(`[data-${a}]`).forEach(x=>{x.oninput=()=>{if(x.value==='')return;e.v[x.dataset[a]]=Math.min(+x.max,Math.max(a=='n'?0:+x.min,Math.round(+x.value)));touch()};x.onchange=()=>{const k=x.dataset[a];e.v[k]=Math.min(+x.max,Math.max(+x.min,e.v[k]));x.value=e.v[k];e.draw()}});
 q('[data-adv]').onchange=x=>{e.adv=x.target.checked;touch()};d.querySelectorAll('[data-p]').forEach(b=>b.onclick=()=>{e.curve=e.curve.map((_,i)=>Math.round(PRESET[b.dataset.p](i)));touch()});
 let last=null;const at=x=>{const b=svg.getBoundingClientRect(),i=Math.max(0,Math.min(15,Math.round(((x.clientX-b.left)/b.width*400-40)/23))),v=Math.max(0,Math.min(100,Math.round(100-((x.clientY-b.top)/b.height*170-12)/1.28)));
  if(last){const n=Math.abs(i-last[0]);for(let k=1;k<n;k++){const j=last[0]+Math.sign(i-last[0])*k;e.curve[j]=Math.round(last[1]+(v-last[1])*k/n)}}e.curve[i]=v;last=[i,v];touch()};
 svg.onpointerdown=x=>{svg.setPointerCapture(x.pointerId);last=null;at(x)};svg.onpointermove=x=>{if(svg.hasPointerCapture(x.pointerId))at(x)};
 const save=async()=>{e.busy=true;e.draw();say('Saving…');try{const sent=JSON.stringify([e.v,e.adv&&e.curve]),a=await post('/pattern',JSON.stringify({which:w,...e.v,curve:e.adv?e.curve:null}));if(a.error){say('⚠ '+a.error);return false}if(sent==JSON.stringify([e.v,e.adv&&e.curve])){e.dirty=false;say('✓ Saved on the board')}return true}catch(x){say('⚠ live_view.py is not running');return false}finally{e.busy=false;e.draw()}};
 q('[data-save]').onclick=save;q('[data-try]').onclick=async()=>{if(!await save())return;const n=reply[0],s=await send('buzz '+w);if(s.error){say('⚠ Not connected');return}for(let k=0;k<30&&reply[0]==n;k++)await wait(100);
  say(reply[0]==n?'✓ Saved, but no answer to the test':reply[1]=='ok'?'✓ Saved and buzzing':'✓ Saved. To try it, finish the calibration first')};e.draw()}
function patterns(j){if(!j.patterns)return;for(const w in ED){const e=ED[w],c=j.curves&&j.curves[w],s=JSON.stringify([j.patterns[w],c]);if(e.dirty||e.busy||s==e.seen)continue;e.seen=s;e.v={...j.patterns[w]};e.adv=!!c;if(c)e.curve=[...c];e.draw()}}
document.querySelectorAll('.rose').forEach(g=>g.innerHTML=['N','E','S','W'].map((n,i)=>`<g transform="rotate(${i*90})"><text y="-41" fill="${n=='N'?'var(--rec)':'var(--ink2)'}">${n}</text></g>`).join(''));
// The same sum as on the board, so that both always agree. rows: how many readings to average
const measured=(j,rows)=>{const P=D.slice(-rows).filter(r=>r[2]!==null);if(!j.want||j.status!='ok'||j.calibrating||!P.length||!j.front||!j.side)return null;
 const B=[2,3,4].map(i=>P.reduce((s,r)=>s+r[i],0)/P.length);return{a:(Math.atan2(-dotp(B,j.side),dotp(B,j.front))*180/Math.PI+360)%360,up:dotp(B,crossed(j.side,j.front))/Math.hypot(...B)}};
function azimuth(j){const m=measured(j,8);let msg='',a=null;
 if(!j.want||j.status!='ok')msg='No readings';else if(j.calibrating)msg='Available once the calibration is finished';else if(!j.front||!j.side)msg='Waiting for the board’s settings';else if(!m)msg='No readings';
 else if(Math.abs(m.up)<.6)msg='Hold the box the way you wear it: it seems tilted';else{a=m.a;msg=m.up>0?'East and west are swapped: see “Set the direction”':'From magnetic north, clockwise. Valid when the box is upright, as worn.'}
 $('flipped').hidden=!(m&&m.up>=.6); // the field points down here
 const n=a===null?null:Math.round(a)%360;$('az').textContent=n===null?'–':n+'° '+['N','NE','E','SE','S','SW','W','NW'][Math.round(n/45)%8];$('azmsg').textContent=msg;$('rose').setAttribute('transform',`rotate(${n===null?0:-a})`);$('rose').setAttribute('opacity',n===null?.3:1);$('needle').setAttribute('transform',`rotate(${n===null?0:a})`);$('needle').setAttribute('opacity',n===null?.3:1)}
$('flip').onclick=async()=>{if(!last||!last.front||!last.side)return;const u=crossed(last.side,last.front),s=await send('axes '+[...last.front,...u.map(x=>-x)].map(x=>Math.round(1000*x)).join(' '));if(s.error)$('hmsg').textContent='⚠ '+s.error;else handDirty=false};
$('cal').onclick=()=>send('calibrate');
$('cmd').onsubmit=e=>{e.preventDefault();if($('line').value)send($('line').value);$('line').select()};
$('strip').onmousemove=e=>hover=e.offsetX;$('strip').onmouseleave=()=>hover=null;poll().then(list);
</script></html>"""

if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", WEB), Handler)
    threading.Thread(target=reader, daemon=True).start()
    print(f"Open http://localhost:{WEB}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
