"""Sends a new program to the compass through its own bootloader (see bootloader/).
A link needs write(data) and read(n), which returns at least 1 byte, or b"" after a
short silence."""

import time
import zlib

PAGE = 128
LIMIT = 0x7800  # the bootloader starts here


class UpdateError(Exception):
    pass


class Garbled(Exception):
    pass


def load_hex(path):
    image = bytearray()
    for line in open(path):
        line = line.strip()
        if not line:
            continue
        rec = bytes.fromhex(line[1:])
        if line[0] != ":" or sum(rec) & 0xFF or rec[3] not in (0, 1):
            raise UpdateError("This program file is damaged")
        if rec[3] == 1:
            break
        start = rec[1] << 8 | rec[2]
        end = start + rec[0]
        if end > LIMIT:
            raise UpdateError("This program is too large")
        image.extend(b"\xff" * (end - len(image)))
        image[start:end] = rec[4:-1]
    if not image:
        raise UpdateError("This program file is empty")
    return bytes(image) + b"\xff" * (-len(image) % PAGE)


class Updater:
    def __init__(self, link, progress=lambda done, total: None, clock=time.monotonic):
        self.link, self.progress, self.clock = link, progress, clock

    def read(self, n, patience=2.0):
        data, last = b"", self.clock()
        while len(data) < n:
            new = self.link.read(n - len(data))
            if new:
                data, last = data + new, self.clock()
            elif self.clock() - last > patience:
                raise Garbled
        return data

    def drain(self, quiet):
        last = self.clock()
        while self.clock() - last < quiet:
            if self.link.read(200):
                last = self.clock()

    def sync(self, patience):
        """The bootloader measures the speed on "0": send it alone, then wait."""
        end = self.clock() + patience
        while self.clock() < end:
            self.link.write(b"0 ")
            try:
                if self.read(2, 0.4) == b"\x14\x10":
                    return
            except Garbled:
                continue
            self.drain(0.3)
        raise UpdateError("The bootloader does not answer")

    def ask(self, command, n=0):
        self.link.write(command + b" ")
        reply = self.read(n + 2)
        if reply[0] != 0x14 or reply[-1] != 0x10:
            raise Garbled
        return reply[1:-1]

    def differing(self, pages):
        self.ask(b"U\x00\x00")
        sums = self.ask(bytes([0x43, len(pages)]), 4 * len(pages))
        return [i for i, p in enumerate(pages) if sums[4 * i : 4 * i + 4] != zlib.crc32(p).to_bytes(4, "little")]

    def run(self, image, patience=12):
        """Returns the number of pages that were sent."""
        pages = [image[i : i + PAGE] for i in range(0, len(image), PAGE)]
        sent = failures = 0
        self.sync(patience)
        while True:
            try:
                if self.ask(b"u", 3) != b"\x1e\x95\x0f":
                    raise Garbled
                todo = self.differing(pages)
                if not todo:
                    break
                for k, i in enumerate(todo):
                    self.progress(k, len(todo))
                    self.ask(b"U" + (i * PAGE // 2).to_bytes(2, "little"))
                    self.ask(b"d\x00\x80F" + pages[i])
                    sent += 1
                self.progress(len(todo), len(todo))
            except Garbled:
                failures += 1
                if failures > 20:
                    raise UpdateError("Too many transmission errors") from None
                self.drain(0.5)
                self.sync(patience)
        # everything is verified: the bootloader restores page 0 and starts the program
        try:
            self.ask(b"Q")
        except Garbled:
            pass  # the reply may be lost; the caller sees whether the program answers
        return sent
