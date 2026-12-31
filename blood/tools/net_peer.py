"""The other end of the network cable, for tests: gives out an address, knows one name, serves pages and, when it is
told to, behaves as badly as a network can."""
import random
import socket
import struct
import threading
import time
from pathlib import Path

MAC = bytes.fromhex("525500000001")
IP = bytes([10, 9, 8, 1])
GUEST = bytes([10, 9, 8, 77])
ALL = b"\xff" * 6


def checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\0"
    total = sum(struct.unpack(f">{len(data) // 2}H", data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total ^ 0xFFFF


def packet(proto: int, body: bytes, to: bytes = GUEST) -> bytes:
    head = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(body), 1, 0, 64, proto, 0, IP, to)
    return head[:10] + struct.pack(">H", checksum(head)) + head[12:] + body


def covered(proto: int, body: bytes, at: int, to: bytes = GUEST) -> bytes:
    """`body` with its checksum put in at `at`."""
    body = body[:at] + b"\0\0" + body[at + 2:]
    value = checksum(IP + to + struct.pack(">BBH", 0, proto, len(body)) + body) or 0xFFFF
    return body[:at] + struct.pack(">H", value) + body[at + 2:]


class Peer:
    def __init__(self, folder: Path, pages: dict[str, bytes], hostile: bool = False):
        folder.mkdir(parents=True, exist_ok=True)
        self.ours, self.theirs = folder / "peer.sock", folder / "qemu.sock"
        for path in (self.ours, self.theirs):
            path.unlink(missing_ok=True)
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.socket.bind(str(self.ours))
        self.socket.settimeout(0.02)
        self.pages, self.hostile = pages, hostile
        self.random = random.Random(7)
        self.guest_mac = ALL
        self.frames = 0
        self.kinds: list[str] = []
        self.requests: list[str] = []
        self.connections: dict[int, dict] = {}
        self.held: bytes | None = None
        self.running = True
        self.error: Exception | None = None
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def arguments(self) -> list[str]:
        return ["-netdev", f"dgram,id=n0,local.type=unix,local.path={self.theirs},remote.type=unix,remote.path={self.ours}"]

    def close(self):
        self.running = False
        self.thread.join(5)
        self.socket.close()
        if self.error:
            raise RuntimeError(f"the test network failed: {self.error!r}")

    # Sending

    def put(self, frame: bytes):
        try:
            self.socket.sendto(frame.ljust(60, b"\0"), str(self.theirs))
        except (FileNotFoundError, ConnectionRefusedError, BlockingIOError, TimeoutError):
            pass

    def send(self, kind: int, body: bytes, to: bytes | None = None):
        frame = (to or self.guest_mac) + MAC + struct.pack(">H", kind) + body
        if not self.hostile:
            return self.put(frame)
        r = self.random
        for _ in range(r.randrange(3)):
            self.put(self.damaged(frame))
        chance = r.random()
        if chance < 0.08:
            return
        if chance < 0.16 and self.held is None:
            self.held = frame
            return
        self.put(frame)
        if chance > 0.92:
            self.put(frame)
        if self.held is not None:
            self.put(self.held)
            self.held = None

    def damaged(self, frame: bytes) -> bytes:
        """A frame that looks real from the outside: some bytes changed, or cut short."""
        r = self.random
        data = bytearray(frame)
        for _ in range(r.randrange(1, 6)):
            data[r.randrange(12, len(data))] = r.randrange(256)
        if r.random() < 0.3:
            data = data[:r.randrange(14, len(data) + 1)]
        if r.random() < 0.2:
            data += r.randbytes(r.randrange(1, 1514 - min(len(data), 1513) + 1))
        return bytes(data[:1514])

    def forged(self):
        """Right checksums around contents nobody should believe."""
        r = self.random
        junk = r.randbytes(r.randrange(0, 80))
        ports = [struct.pack(">HH", 53, 50000), struct.pack(">HH", 67, 68), struct.pack(">HH", 80, 50000)]
        for port in ports:
            udp = port + struct.pack(">HH", 8 + len(junk), 0) + junk
            self.put(self.guest_mac + MAC + b"\x08\x00" + packet(17, covered(17, udp, 6)))
        for own, link in list(self.connections.items()):
            offset, flags = r.choice([5, 6, 15]), r.choice([0x04, 0x02, 0x11, 0x10, 0x3F])
            # Far from the numbers in use: a guess, and a lie.
            sequence = link["una"] + r.randrange(1 << 20, 1 << 31) & 0xFFFFFFFF
            tcp = struct.pack(">HHIIBBHHH", 80, own, sequence, r.randrange(1 << 32), offset << 4, flags, 0, 0, 0) + junk
            self.put(self.guest_mac + MAC + b"\x08\x00" + packet(6, covered(6, tcp, 16)))

    # Receiving

    def run(self):
        try:
            while self.running:
                try:
                    self.take(self.socket.recv(4096))
                except (TimeoutError, BlockingIOError):
                    pass
                for own in list(self.connections):
                    if time.monotonic() - self.connections[own]["at"] > 0.15:
                        self.push(own, again=True)
        except Exception as error:  # noqa: BLE001 - shown by close()
            self.error = error

    def take(self, frame: bytes):
        self.frames += 1
        self.guest_mac = frame[6:12]
        kind, body = struct.unpack(">H", frame[12:14])[0], frame[14:]
        if self.hostile and self.random.random() < 0.3:
            self.forged()
        if kind == 0x0806:
            self.kinds.append("arp question" if body[7] == 1 else "arp answer")
            if body[7] == 1 and body[24:28] == IP:
                self.send(0x0806, struct.pack(">HHBBH", 1, 0x0800, 6, 4, 2) + MAC + IP + body[8:18])
            return
        assert kind == 0x0800 and checksum(body[:20]) == 0, frame.hex()
        length = struct.unpack(">H", body[2:4])[0]
        inner, proto, source, target = body[20:length], body[9], body[12:16], body[16:20]
        if proto in (6, 17):
            assert checksum(source + target + struct.pack(">BBH", 0, proto, len(inner)) + inner) == 0, frame.hex()
        if proto == 1:
            self.kinds.append("ping")
            answer = b"\0\0\0\0" + inner[4:]
            self.send(0x0800, packet(1, answer[:2] + struct.pack(">H", checksum(answer)) + answer[4:]))
        elif proto == 17:
            source_port, port = struct.unpack(">HH", inner[:4])
            if port == 67:
                self.dhcp(inner[8:])
            elif port == 53:
                self.dns(source_port, inner[8:])
        elif proto == 6:
            self.tcp(inner)

    def udp(self, source: int, port: int, body: bytes):
        self.send(0x0800, packet(17, covered(17, struct.pack(">HHHH", source, port, 8 + len(body), 0) + body, 6)))

    def dhcp(self, m: bytes):
        kind = m[242]
        self.kinds.append(f"dhcp {kind}")
        options = bytes([53, 1, 2 if kind == 1 else 5, 54, 4, *IP, 1, 4, 255, 255, 255, 0, 3, 4, *IP, 6, 4, *IP, 51, 4, 0, 0, 14, 16, 255])
        head = b"\2\1\6\0" + m[4:8] + b"\0" * 8 + GUEST + IP + b"\0" * 4 + m[28:44] + b"\0" * 192
        self.udp(67, 68, head + b"\x63\x82\x53\x63" + options)

    def dns(self, port: int, m: bytes):
        end = m.index(b"\0", 12) + 5
        name, at = [], 12
        while m[at]:
            name.append(m[at + 1:at + 1 + m[at]].decode())
            at += 1 + m[at]
        self.kinds.append("dns " + ".".join(name))
        if name != ["page", "test"]:
            return self.udp(53, port, m[:2] + b"\x81\x83\0\1\0\0\0\0\0\0" + m[12:end])
        alias = b"\xc0\x0c\0\5\0\1\0\0\0\x09\0\2\xc0\x0c"
        answer = b"\xc0\x0c\0\1\0\1\0\0\0\x09\0\4" + IP
        self.udp(53, port, m[:2] + b"\x81\x80\0\1\0\2\0\0\0\0" + m[12:end] + alias + answer)

    def tcp(self, m: bytes):
        own, port, sequence, confirmed, offset, flags, window = struct.unpack(">HHIIBBH", m[:16])
        data = m[(offset >> 4) * 4:]
        if port != 80:
            return self.segment(own, 0, sequence + 1, 0x14, source=port)
        if flags & 4:
            self.connections.pop(own, None)
            return
        if flags & 2:
            self.connections.setdefault(own, {"una": 0xFFFFF000, "base": 0xFFFFF001, "expected": sequence + 1 & 0xFFFFFFFF, "data": None})
            link = self.connections[own]
            link["at"] = time.monotonic()
            return self.segment(own, 0xFFFFF000, link["expected"], 0x12)
        link = self.connections.get(own)
        if link is None:
            return
        if data and link["data"] is None and sequence == link["expected"]:
            link["expected"] = sequence + len(data) & 0xFFFFFFFF
            path = data.split()[1].decode()
            self.requests.append(path)
            link["data"], link["una"] = self.pages[path], 0xFFFFF001
        if link["data"] is None:
            return
        done = confirmed - link["base"] & 0xFFFFFFFF
        if done <= len(link["data"]) + 1:
            before = link["una"] - link["base"] & 0xFFFFFFFF
            if done > before or data:
                link["una"], link["window"], link["at"] = confirmed, window, time.monotonic()
                self.push(own)

    def push(self, own: int, again: bool = False):
        """Sends what fits into the window and was not sent yet; `again` starts at the first byte not confirmed."""
        link = self.connections[own]
        if again:
            link["at"] = time.monotonic()
        if link["data"] is None:
            return self.segment(own, 0xFFFFF000, link["expected"], 0x12)
        start = link["una"] - link["base"] & 0xFFFFFFFF
        at, end = start if again else max(start, link.get("sent", 0)), min(len(link["data"]), start + link["window"])
        while at < end or at == len(link["data"]) and link.get("sent") != at + 1:
            piece = link["data"][at:min(end, at + 1400)]
            last = at + len(piece) == len(link["data"])
            self.segment(own, link["base"] + at & 0xFFFFFFFF, link["expected"], 0x11 if last else 0x10, piece)
            at += len(piece)
            link["sent"] = at + last
            if last:
                break

    def segment(self, own: int, sequence: int, confirmed: int, flags: int, data: bytes = b"", source: int = 80):
        head = struct.pack(">HHIIBBHHH", source, own, sequence & 0xFFFFFFFF, confirmed & 0xFFFFFFFF, 0x50, flags, 8192, 0, 0)
        self.send(0x0800, packet(6, covered(6, head + data, 16)))
