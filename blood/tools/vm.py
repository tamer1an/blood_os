"""A QEMU machine with the Blood kernel that a test can type into, click in and take pictures of."""
import json
import os
import shutil
import socket
import struct
import subprocess
import time
import zlib
from pathlib import Path

OVMF = Path("/usr/share/OVMF")
KEYS = {" ": "spc", "\n": "ret", "\t": "tab", ".": "dot", "/": "slash", "-": "minus", ",": "comma", ";": "semicolon",
        "\\": "backslash", "=": "equal", "'": "apostrophe", "[": "bracket_left", "]": "bracket_right", "`": "grave_accent"}
SHIFTED = {"_": "minus", ":": "semicolon", "?": "slash", "!": "1", ">": "dot", "<": "comma", "|": "backslash",
           '"': "apostrophe", "+": "equal", "*": "8", "(": "9", ")": "0", "&": "7", "$": "4", "{": "bracket_left", "}": "bracket_right", "~": "grave_accent", "@": "2", "#": "3", "%": "5"}

# Without it QEMU works out every instruction itself, which takes about 60 times as long.
# NO_KVM=1 asks for that: only then can QEMU play a processor of another maker with its virtualisation.
KVM = Path("/dev/kvm").exists() and not os.environ.get("NO_KVM")


class Machine:
    def __init__(self, out: Path, name: str, args: list[str], memory: str = "256M", cpu: str = "max",
                 variables: Path = OVMF / "OVMF_VARS_4M.fd"):
        self.dir = out / "vm" / name
        shutil.rmtree(self.dir, ignore_errors=True)
        self.dir.mkdir(parents=True)
        self.log = self.dir / "serial.log"
        self.log.write_bytes(b"")
        shutil.copy2(variables, self.dir / "vars.fd")
        # The console puts the pointer in the middle.
        self.pointer = (640, 400)
        qmp = self.dir / "qmp"
        command = [
            "qemu-system-x86_64", "-m", memory, "-cpu", cpu, "-smp", "4", "-display", "none", "-net", "none",
            "-serial", f"file:{self.log}", "-qmp", f"unix:{qmp},server=on,wait=off",
            "-drive", f"if=pflash,format=raw,readonly=on,file={OVMF / 'OVMF_CODE_4M.fd'}",
            "-drive", f"if=pflash,format=raw,file={self.dir / 'vars.fd'}", *args,
        ]
        if KVM:
            command += ["-enable-kvm"]
        self.process = subprocess.Popen(command)
        deadline = time.monotonic() + 10
        while not qmp.exists():
            if time.monotonic() > deadline or self.process.poll() is not None:
                raise RuntimeError("QEMU did not start")
            time.sleep(0.05)
        self.socket = socket.socket(socket.AF_UNIX)
        # The file is there a moment before QEMU listens on it.
        while True:
            try:
                self.socket.connect(str(qmp))
                break
            except ConnectionRefusedError:
                if self.process.poll() is not None:
                    raise
                time.sleep(0.05)
        self.stream = self.socket.makefile("rw")
        self.stream.readline()
        self.call("qmp_capabilities")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.process.kill()
        self.process.wait()
        self.socket.close()

    def call(self, name: str, **arguments):
        self.stream.write(json.dumps({"execute": name, "arguments": arguments}) + "\n")
        self.stream.flush()
        while True:
            answer = json.loads(self.stream.readline())
            if "error" in answer:
                raise RuntimeError(f"{name}: {answer['error']}")
            if "return" in answer:
                return answer["return"]

    def text(self) -> str:
        return self.log.read_text("utf-8", "replace")

    def wait(self, mark: str, seconds: float = 60, after: int = 0) -> int:
        """Waits for `mark` on the serial port and returns where it ends."""
        deadline = time.monotonic() + seconds
        while True:
            at = self.text().find(mark, after)
            if at >= 0:
                return at + len(mark)
            if time.monotonic() > deadline or self.process.poll() is not None:
                raise RuntimeError(f"no {mark!r} on the serial port:\n{self.text()[-3000:]}")
            time.sleep(0.1)

    def key(self, *codes: str, hold: int = 30):
        self.call("send-key", keys=[{"type": "qcode", "data": code} for code in codes], **{"hold-time": hold})
        time.sleep(hold / 1000 + 0.04)

    def type(self, text: str):
        for ch in text:
            if ch in SHIFTED:
                self.key("shift", SHIFTED[ch])
            elif ch.isupper():
                self.key("shift", ch.lower())
            else:
                self.key(KEYS.get(ch, ch))

    def move(self, dx: int, dy: int):
        self.call("input-send-event", events=[
            {"type": "rel", "data": {"axis": "x", "value": dx}}, {"type": "rel", "data": {"axis": "y", "value": dy}}])
        time.sleep(0.03)

    def go(self, x: int, y: int):
        """Moves the pointer to a place on a 1280x800 screen, in steps a PS/2 mouse can report."""
        while self.pointer != (x, y):
            step = [max(-40, min(40, to - at)) for to, at in zip((x, y), self.pointer)]
            self.move(*step)
            self.pointer = (self.pointer[0] + step[0], self.pointer[1] + step[1])

    def click(self, x: int, y: int):
        self.go(x, y)
        time.sleep(0.1)
        self.button()
        time.sleep(0.5)

    def button(self, name: str = "left"):
        for down in (True, False):
            self.call("input-send-event", events=[{"type": "btn", "data": {"button": name, "down": down}}])
            time.sleep(0.12)

    def shot(self, name: str) -> Path:
        """Saves the screen as PNG."""
        raw = self.dir / f"{name}.ppm"
        self.call("screendump", filename=str(raw))
        fields = raw.read_bytes().split(maxsplit=4)
        width, height = int(fields[1]), int(fields[2])
        pixels = raw.read_bytes()[-width * height * 3:]
        rows = b"".join(b"\0" + pixels[y * width * 3:(y + 1) * width * 3] for y in range(height))
        raw.unlink()

        def chunk(kind: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

        path = self.dir / f"{name}.png"
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                         + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
        return path
