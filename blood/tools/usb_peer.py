"""A USB device played by a script, for what QEMU's own devices never do: stop answering. It speaks the usbredir
protocol to QEMU's `usb-redir` device."""
import socket
import struct
import threading
import time
from pathlib import Path

HELLO, CONNECT, RESET, INTERFACES, ENDPOINTS = 0, 1, 3, 4, 5
SET_CONFIG, GET_CONFIG, CONFIG_STATUS, SET_ALT, GET_ALT, ALT_STATUS = 6, 7, 8, 9, 10, 11
START_INTERRUPT, STOP_INTERRUPT, INTERRUPT_STATUS, CANCEL = 15, 16, 17, 21
CONTROL, BULK = 100, 101
CANCELLED, STALL = 1, 4
HIGH_SPEED = 2
# The optional parts xHCI needs: packet sizes of endpoints, identifiers of 64 bits and lengths of 32.
CAPABILITIES = 1 << 4 | 1 << 5 | 1 << 6
NO_ENDPOINT, CONTROL_ENDPOINT, BULK_ENDPOINT, INTERRUPT_ENDPOINT = 255, 0, 2, 3


class Peer:
    """`kind` is "hub", four empty ports, or "disk", a drive with the contents of `image`. Nothing is plugged in
    before `plug`. While `silent` is set, a hub answers nothing and a drive takes commands without answering.
    `pauses` are the seconds a drive needs after its device descriptor and after the head of its configuration.
    Asked for its configuration sooner, it answers nothing until the next reset of its port."""

    def __init__(self, folder: Path, kind: str, port: int = 0, image: Path | None = None,
                 ids: tuple[int, int] = (0x1209, 0x0001), pauses: tuple[float, float] = (0, 0)):
        folder.mkdir(parents=True, exist_ok=True)
        self.path, self.kind, self.port = folder / f"{kind}.usb", kind, port
        self.path.unlink(missing_ok=True)
        self.silent = False
        self.unanswered = 0
        self.open = {}
        self.socket = None
        self.image = image
        self.ids, self.pauses = ids, pauses
        self.ready, self.hung, self.hangs = 0.0, False, 0
        self.reset()

    def reset(self):
        """Forgets the command in progress: what goes to the computer, and where data from it goes."""
        self.reply, self.target, self.missing = [], 0, 0

    def arguments(self, bus: str = "xhci.0") -> list[str]:
        place = f",port={self.port}" if self.port else ""
        return ["-chardev", f"socket,id=peer-{self.kind},path={self.path},server=on,wait=off",
                "-device", f"usb-redir,chardev=peer-{self.kind},bus={bus}{place}"]

    def plug(self):
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.connect(str(self.path))
        hello = b"blood-os test".ljust(64, b"\0") + struct.pack("<I", CAPABILITIES)
        self.socket.sendall(struct.pack("<III", HELLO, len(hello), 0) + hello)
        self.read(struct.unpack("<III", self.read(12))[1])
        device_class = 9 if self.kind == "hub" else 0
        inside = (9, 0, 0) if self.kind == "hub" else (8, 6, 0x50)
        self.send(INTERFACES, 0, struct.pack("<I", 1) + b"".join(bytes([value]) + bytes(31) for value in (0, *inside)))
        types, intervals, sizes = [NO_ENDPOINT] * 32, [0] * 32, [0] * 32
        types[0] = types[16] = CONTROL_ENDPOINT
        sizes[0] = sizes[16] = 64
        if self.kind == "hub":
            types[17], intervals[17], sizes[17] = INTERRUPT_ENDPOINT, 12, 1
        else:
            types[17] = types[2] = BULK_ENDPOINT
            sizes[17] = sizes[2] = 512
        self.send(ENDPOINTS, 0, bytes(types) + bytes(intervals) + bytes(32) + struct.pack("<32H", *sizes))
        self.send(CONNECT, 0, struct.pack("<BBBBHH", HIGH_SPEED, device_class, 0, 0, *self.ids))
        threading.Thread(target=self.run, daemon=True).start()

    def send(self, kind: int, ident: int, body: bytes):
        self.socket.sendall(struct.pack("<IIQ", kind, len(body), ident) + body)

    def read(self, count: int) -> bytes:
        data = b""
        while len(data) < count:
            part = self.socket.recv(count - len(data))
            if not part:
                raise ConnectionError
            data += part
        return data

    def run(self):
        try:
            while True:
                kind, length, ident = struct.unpack("<IIQ", self.read(16))
                self.answer(kind, ident, self.read(length))
        except OSError:
            pass

    def answer(self, kind: int, ident: int, body: bytes):
        if kind == RESET:
            self.hung, self.ready = False, 0.0
            self.reset()
        elif self.hung and kind in (CONTROL, BULK):
            self.ignore(kind, ident, body[:10])
        elif kind in (SET_CONFIG, GET_CONFIG):
            self.send(CONFIG_STATUS, ident, bytes([0, 1]))
        elif kind in (SET_ALT, GET_ALT):
            self.send(ALT_STATUS, ident, bytes([0, 0, 0]))
        elif kind in (START_INTERRUPT, STOP_INTERRUPT):
            self.send(INTERRUPT_STATUS, ident, bytes([0, body[0]]))
        elif kind == CONTROL:
            if self.silent and self.kind == "hub":
                self.ignore(kind, ident, body[:10])
                return
            endpoint, request, to, _, value, index, length = struct.unpack("<BBBBHHH", body[:10])
            if self.too_early(to, request, value >> 8, length):
                self.hung = True
                self.hangs += 1
                self.ignore(kind, ident, body[:10])
                return
            data = self.control(to, request, value, length)
            status = STALL if data is None else 0
            data = data or b""
            size = len(data) if to & 0x80 else length
            self.send(CONTROL, ident, struct.pack("<BBBBHHH", endpoint, request, to, status, value, index, size) + data)
        elif kind == BULK and self.silent:
            self.ignore(kind, ident, body[:10])
            self.reset()
        elif kind == CANCEL and ident in self.open:
            # QEMU uses the number again later and would take that answer for this one.
            request, head = self.open.pop(ident)
            at = 3 if request == CONTROL else 1
            self.send(request, ident, head[:at] + bytes([CANCELLED]) + head[at + 1:])
        elif kind == BULK:
            endpoint, _, low, stream, high = struct.unpack("<BBHIH", body[:10])
            data = b""
            if endpoint & 0x80:
                data = self.reply.pop(0) if self.reply else b""
            elif self.missing:
                self.store(body[10:])
            else:
                self.command(body[10:])
            size = len(data) if endpoint & 0x80 else low | high << 16
            self.send(BULK, ident, struct.pack("<BBHIH", endpoint, 0, size & 0xFFFF, stream, size >> 16) + data)

    def too_early(self, to: int, request: int, descriptor: int, length: int) -> bool:
        if not any(self.pauses) or (to, request) != (0x80, 6):
            return False
        now = time.monotonic()
        if descriptor == 1:
            self.ready = now + self.pauses[0]
        elif descriptor == 2:
            if now < self.ready:
                return True
            if length <= 9:
                self.ready = now + self.pauses[1]
        return False

    def ignore(self, kind: int, ident: int, head: bytes):
        self.unanswered += 1
        self.open[ident] = (kind, head)

    def store(self, data: bytes):
        with open(self.image, "r+b") as file:
            file.seek(self.target)
            file.write(data)
        self.target += len(data)
        self.missing -= len(data)

    def command(self, block: bytes):
        """One SCSI command in the wrapping of USB drives."""
        tag, wanted, op = block[4:8], struct.unpack("<I", block[8:12])[0], block[15]
        at, count = struct.unpack(">I", block[17:21])[0] * 512, struct.unpack(">H", block[22:24])[0] * 512
        known = True
        data = b""
        if op == 0x12:
            data = b"\x00\x80\x04\x02\x1f\0\0\0" + b"SCRIPT  " + b"SLOW STICK      " + b"1.0 "
        elif op == 0x25:
            data = struct.pack(">II", self.image.stat().st_size // 512 - 1, 512)
        elif op == 0x03:
            data = bytes([0x70, 0, 5, 0, 0, 0, 0, 10, 0, 0, 0, 0, 0x20, 0, 0, 0, 0, 0])
        elif op == 0x28:
            with open(self.image, "rb") as file:
                file.seek(at)
                data = file.read(count)
        elif op == 0x2A:
            self.target, self.missing = at, count
        else:
            known = op in (0x00, 0x1B, 0x1E, 0x35)
        data = data[:wanted]
        left = 0 if op == 0x2A else wanted - len(data)
        # A whole answer goes out as one transfer; a refused one with data expected needs an empty one first.
        self.reply = [data] if wanted and block[12] & 0x80 else []
        self.reply.append(b"USBS" + tag + struct.pack("<IB", left, 0 if known else 1))

    def control(self, to: int, request: int, value: int, length: int) -> bytes | None:
        """The data for a request, or None to refuse it."""
        if self.kind == "disk" and to == 0xA1 and request == 0xFE:
            return b"\0"
        if self.kind == "disk" and to == 0x21 and request == 0xFF:
            self.reset()
        if to == 0x80 and request == 6:
            return self.descriptor(value >> 8, length)
        if self.kind == "hub" and to == 0xA0 and request == 6:
            return bytes([9, 0x29, 4, 0, 0, 10, 0, 0, 0xFF])[:length]
        if self.kind == "hub" and to == 0xA3 and request == 0:
            return struct.pack("<HH", 0x100, 0)[:length]
        return b"" if to & 0x80 == 0 else None

    def descriptor(self, kind: int, length: int) -> bytes | None:
        hub = self.kind == "hub"
        if kind == 1:
            return struct.pack("<BBHBBBBHHHBBBB", 18, 1, 0x200, 9 if hub else 0, 0, 0, 64, *self.ids, 0x100, 0, 0, 0, 1)[:length]
        if kind == 2:
            ends = [(0x81, 3, 1, 12)] if hub else [(0x81, 2, 512, 0), (0x02, 2, 512, 0)]
            inside = (9, 0, 0) if hub else (8, 6, 0x50)
            rest = struct.pack("<BBBBBBBBB", 9, 4, 0, 0, len(ends), *inside, 0)
            rest += b"".join(struct.pack("<BBBBHB", 7, 5, *end) for end in ends)
            return (struct.pack("<BBHBBBBB", 9, 2, 9 + len(rest), 1, 1, 0, 0x80, 50) + rest)[:length]
        return None
