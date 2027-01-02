"""Use the kernel as a person would, on every kind of disk, keyboard and mouse QEMU has."""
import hashlib
import http.server
import random
import shutil
import struct
import subprocess
import sys
import threading
import time
import uuid
import zlib
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
import test_model as tiny_model
from net_peer import MAC, Peer
from usb_peer import Peer as UsbPeer
from vm import KVM, Machine

from scripts.config import ProjectConfig
from scripts.mkfat_image import build_disk_image, release_files, room_for
from scripts.modules import select

OUT = Path(sys.argv[1])
PROGRAMS = ["hello", "session", "chat"]
FATAL = ["[rt] halted", "blood trap", "PANIC:", "unhandled CPU exception", "smoke test FAILED"]


def run(*command, input: str | None = None) -> str:
    return subprocess.run([str(part) for part in command], input=input, check=True, capture_output=True, text=True).stdout


def disk(name: str, megabytes: int = 64, boot: bool = True, kind: str = "fat") -> Path:
    path = OUT / "vm" / f"{name}.img"
    path.parent.mkdir(exist_ok=True)
    path.unlink(missing_ok=True)
    with open(path, "wb") as file:
        file.truncate(megabytes << 20)
    if kind == "exfat":
        run("mkfs.exfat", "-L", "DATA", path)
    elif kind == "ntfs":
        run("mkntfs", "-F", "-q", "-L", "DATA", path)
        note = path.with_suffix(".txt")
        note.write_text("kept on ntfs\n")
        run("ntfscp", "-q", path, note, "note.txt")
    else:
        run("mkfs.vfat", "-F", "32", "-n", "BLOODOS", path)
        (path.with_suffix(".txt")).write_text("line one\nline two\n")
        run("mcopy", "-i", path, path.with_suffix(".txt"), "::/note.txt")
    if boot:
        run("mmd", "-i", path, "::/EFI", "::/EFI/BOOT")
        run("mcopy", "-i", path, OUT / "BOOTX64.EFI", "::/EFI/BOOT/BOOTX64.EFI")
        run("mmd", "-i", path, "::/APPS")
        for name in PROGRAMS:
            run("mcopy", "-i", path, OUT / "user" / f"{name}.elf", f"::/APPS/{name.upper()}.MXE")
    return path


ESP_START = 2048
ESP = uuid.UUID("c12a7328-f81f-11d2-ba4b-00a0c93ec93b")


def gpt_disk(name: str, megabytes: int = 96) -> Path:
    """A disk with a GUID partition table and one empty EFI system partition."""
    path = OUT / "vm" / f"{name}.img"
    path.unlink(missing_ok=True)
    sectors = megabytes * 2048
    last = sectors - 34
    entry = ESP.bytes_le + uuid.uuid4().bytes_le + struct.pack("<QQQ", ESP_START, last, 0) + "EFI".encode("utf-16le").ljust(72, b"\0")
    entries = entry.ljust(128 * 128, b"\0")
    disk_id = uuid.uuid4().bytes_le

    def header(at: int, other: int, table: int) -> bytes:
        def fields(crc: int) -> bytes:
            return struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 0x10000, 92, crc, 0, at, other, 34, last, disk_id,
                               table, 128, 128, zlib.crc32(entries))
        return fields(zlib.crc32(fields(0))).ljust(512, b"\0")

    protective = struct.pack("<BBBBBBBBII", 0, 0, 2, 0, 0xEE, 0xFF, 0xFF, 0xFF, 1, sectors - 1)
    with open(path, "wb") as file:
        file.truncate(sectors * 512)
        file.write(protective.rjust(462, b"\0").ljust(510, b"\0") + b"\x55\xaa" + header(1, sectors - 1, 2) + entries)
        file.seek((sectors - 33) * 512)
        file.write(entries + header(sectors - 1, 1, sectors - 33))
    run("mkfs.vfat", "-F", "32", "-n", "ESP", "--offset", ESP_START, path, (last - ESP_START + 1) // 2)
    return path


def recovery(m: Machine):
    m.wait("BOOT: input drivers ready")
    time.sleep(0.5)
    m.key("f11")
    m.wait("BOOT: terminal ready")
    time.sleep(1)


def drive(path: Path, ident: str) -> list[str]:
    return ["-drive", f"if=none,id={ident},format=raw,file={path}"]


def healthy(machine: Machine):
    bad = [mark for mark in FATAL if mark in machine.text()]
    if bad:
        raise RuntimeError(f"{bad}\n{machine.text()[-3000:]}")


def command(machine: Machine, line: str, wait: float = 0.8):
    machine.type(line + "\n")
    time.sleep(wait)


def files_survive(name: str, args, path: Path):
    """Writes, copies, moves and deletes from the shell, turns the machine off and checks the volume."""
    with Machine(OUT, name, args) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        for line in ["mkdir sub", "cp note.txt sub/copy.txt", "cp note.txt moved.tmp", "mv moved.tmp Moved.txt",
                     "cp note.txt gone.txt", "rm gone.txt"]:
            command(m, line)
        m.shot("shell")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    run("fsck.vfat", "-n", path)
    listing = run("mdir", "-b", "-/", "-i", path)
    assert run("mtype", "-i", path, "::/sub/copy.txt") == "line one\nline two\n", listing
    assert "Moved.txt" in listing and "gone.txt" not in listing and "moved.tmp" not in listing, listing
    log = run("mtype", "-i", path, "::/BOOT.LOG")
    assert "BOOT: terminal ready" in log, log[-500:]


def test_ahci():
    path = disk("ahci")
    files_survive("ahci", ["-device", "ich9-ahci,id=ahci0", *drive(path, "d0"), "-device", "ide-hd,drive=d0,bus=ahci0.0"], path)


def test_nvme():
    path = disk("nvme")
    files_survive("nvme", [*drive(path, "d0"), "-device", "nvme,serial=BLOODOS,drive=d0"], path)


def test_ata():
    path = disk("ata")
    files_survive("ata", ["-drive", f"if=ide,format=raw,file={path}"], path)


def test_usb_storage():
    path = disk("usb")
    files_survive("usb", ["-device", "qemu-xhci,id=xhci", *drive(path, "d0"), "-device", "usb-storage,bus=xhci.0,drive=d0"], path)


def test_programs():
    """Programs from disk, and the shell commands that use more than one call."""
    path = disk("programs")
    model = path.with_suffix(".gguf")
    model.write_bytes(tiny_model.build())
    run("mcopy", "-i", path, model, "::/tiny.gguf")
    with Machine(OUT, "programs", [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0"]) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, "hello", 1)
        m.shot("hello")
        command(m, "clear")
        command(m, "run session")
        command(m, "some words")
        command(m, "exit")
        command(m, 'write "two words.txt" "kept text"')
        command(m, 'cp "two words.txt" target.txt')
        command(m, 'write target.txt other')
        command(m, 'cp "two words.txt" target.txt')
        m.shot("overwrite")
        command(m, "n")
        # Tab finishes a folder, a file in it, a file of the folder the shell stands in, and a program from anywhere.
        command(m, "mkdir papers")
        command(m, "write papers/letter.txt found by tab")
        command(m, "cp pap\tle\t tabbed.txt")
        command(m, "cd papers")
        command(m, "cp let\t copy.txt")
        command(m, "cat \t", 0.5)
        m.key("ctrl", "a")
        m.key("backspace")
        command(m, "hel\tl\t", 1)
        m.shot("tab")
        command(m, "cd /")
        # Esc at the question, then yes: the copy is made and the file it replaces is not lost.
        command(m, "write esc.txt old")
        command(m, 'cp "two words.txt" esc.txt')
        m.key("esc")
        command(m, "y", 1.5)
        command(m, "cp target.txt apps/../TARGET.TXT -y")
        m.shot("copies")
        for line in ["lang uk", "theme classic", "info", "lang en", "theme toon", "about", "cp none.txt x.txt",
                     "rmdir apps", "drive 9", "uptime", "ram on", "nonsense"]:
            command(m, line)
        m.shot("answers")
        command(m, "gguf tiny.gguf")
        command(m, "gguf tiny.gguf scan", 1.5)
        command(m, "gguf note.txt")
        command(m, "model tiny.gguf", 1.5)
        m.shot("model")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    run("fsck.vfat", "-n", path)
    listing = run("mdir", "-b", "-/", "-i", path)
    assert "HELLO_DIR" in listing, listing
    assert run("mtype", "-i", path, "::/USER.TXT") == "blood os file io\n"
    assert run("mtype", "-i", path, "::/two words.txt") == "kept text\n"
    assert run("mtype", "-i", path, "::/target.txt") == "other\n"
    assert run("mtype", "-i", path, "::/tabbed.txt") == "found by tab\n"
    assert run("mtype", "-i", path, "::/papers/copy.txt") == "found by tab\n"
    assert run("mtype", "-i", path, "::/esc.txt") == "kept text\n"


def image(name: str, **chosen) -> Path:
    """An image as `run.py --dist` makes it."""
    config = ProjectConfig(root_dir=ROOT)
    path = OUT / "vm" / f"{name}.img"
    files = release_files(config, select(**chosen))
    with room_for([len(data) for _, data in files]):
        build_disk_image(path, config, base=files)
    return path


def test_modules():
    """The optional programs on the full image, started from a USB stick by their bare names."""
    path = image("modules", image="full")
    for name, text in {
        "LOOP.LUA": "while true do pcall(write, 'loop.out', 'x') pcall(print, '\\27[2Jtick') end",
        "BIG.LUA": "print(string.rep('a', 200000)) write('big.out', string.rep('b', 3000000)) "
                   "pcall(print, string.rep('c\\n', 400000)) write('big.txt', 'ended')",
        "WAIT.LUA": "while true do pcall(input, 'name? ') end",
        "DEAF.LUA": "local s = string.rep('x', 4000000) while true do local b = s:reverse() end",
    }.items():
        run("mcopy", "-i", f"{path}@@{ESP_START * 512}", "-", f"::/{name}", input=text)
    usb = ["-device", "qemu-xhci", *drive(path, "d0"), "-device", "usb-storage,drive=d0"]
    with Machine(OUT, "modules", usb) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, "view guide.md", 2)
        m.shot("view")
        command(m, "clear")
        command(m, "lua lua/hello.lua Kraplia", 2)
        command(m, "lua lua/primes.lua 100", 3)
        command(m, "lua missing.lua", 1)
        m.shot("lua")
        command(m, "lua BIG.LUA", 9)
        # Esc ends a program that keeps writing, one that waits, and, pressed twice, one that does not look.
        for name, presses in (("LOOP.LUA", 1), ("WAIT.LUA", 1), ("DEAF.LUA", 2)):
            command(m, f"lua {name}", 2)
            for _ in range(presses):
                m.key("esc")
                time.sleep(0.4)
            time.sleep(12 if presses > 1 else 2)
            m.shot(name[:4].lower())
            command(m, f"write {name[:4]}.txt ended", 2)
        command(m, "write after.txt alive", 2)
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    inside = f"{path}@@{ESP_START * 512}"
    primes = run("mtype", "-i", inside, "::/PRIMES.TXT")
    assert primes.split()[-1] == "97" and len(primes.split()) == 25, primes
    assert run("mtype", "-i", inside, "::/after.txt").strip() == "alive"
    assert run("mtype", "-i", inside, "::/big.txt").strip() == "ended"
    assert len(run("mtype", "-i", inside, "::/big.out")) == 3000000
    for name in ("LOOP", "WAIT", "DEAF"):
        assert run("mtype", "-i", inside, f"::/{name}.txt").strip() == "ended", name


def test_grown():
    """An image that had to grow: clusters of 4 KiB, and a file that starts behind cluster 65535."""
    large, small = OUT / "vm" / "LARGE.BIN", OUT / "vm" / "BEHIND.TXT"
    large.parent.mkdir(exist_ok=True)
    with open(large, "wb") as file:
        file.truncate(560 << 20)
    small.write_text("found behind the large file\n")
    path = image("grown", image="mini", extra=[large, small])
    large.unlink()
    with Machine(OUT, "grown", ["-device", "qemu-xhci", *drive(path, "d0"), "-device", "usb-storage,drive=d0"]) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, "cp behind.txt copy.txt", 3)
        command(m, "ls", 1)
        m.shot("grown")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(30)
    assert run("mtype", "-i", f"{path}@@{ESP_START * 512}", "::/copy.txt") == "found behind the large file\n"
    path.unlink()


def test_mini():
    """The system without any module still starts, keeps files and says what is missing."""
    path = image("mini", image="mini")
    with Machine(OUT, "mini", ["-device", "qemu-xhci", *drive(path, "d0"), "-device", "usb-storage,drive=d0"]) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, "lua lua/hello.lua", 1)
        command(m, "chat qwen", 1)
        command(m, "write small.txt enough", 2)
        m.shot("mini")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    assert run("mtype", "-i", f"{path}@@{ESP_START * 512}", "::/small.txt").strip() == "enough"


def test_torture():
    """A hostile program: takes all memory, then 30000 system calls with bad arguments."""
    path = disk("torture")
    run("mcopy", "-i", path, OUT / "user" / "torture.elf", "::/APPS/TORTURE.MXE")
    with Machine(OUT, "torture", [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0"]) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, "torture", 0)
        try:
            m.wait("USER: pid 2 exited 0x7e57", 120)
        except RuntimeError:
            m.shot("stuck")
            raise
        time.sleep(1)
        command(m, "lang en")
        command(m, "write after.txt still here", 1)
        m.shot("after")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    run("fsck.vfat", "-n", path)
    assert run("mtype", "-i", path, "::/FULL.TXT") == "written with no memory left\n"
    assert run("mtype", "-i", path, "::/after.txt") == "still here\n"


def test_chat():
    """Two turns with a generated model; the log says what was made."""
    path = disk("chat")
    model = path.with_suffix(".gguf")
    model.write_bytes(tiny_model.build())
    run("mcopy", "-i", path, model, "::/tiny.gguf")
    with Machine(OUT, "chat", [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0"]) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, "chat")
        command(m, "tiny --temp x")
        command(m, "chat note.txt", 1)
        command(m, "chat tiny -v -i --bench -n 12 -l chat.log", 2)
        m.shot("ready")
        command(m, "Hi", 2)
        command(m, "And", 2)
        m.shot("turns")
        command(m, "exit", 1)
        m.shot("left")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    log = run("mtype", "-i", path, "::/chat.log")
    assert log.startswith("BLOOD OS CHAT LOG\napp: chat 0.1.11\n"), log
    assert log.count("--- turn ---") == 2 and log.count("generated: 12 tokens") == 2, log


def talk(name: str, path: Path, lines: list[tuple[str, float]], **machine) -> str:
    """Boots the disk, types the lines and returns what chat wrote to chat.log."""
    with Machine(OUT, name, [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0"], **machine) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        for line, wait in lines:
            command(m, line, wait)
        m.shot("end")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    return run("mtype", "-i", path, "::/chat.log")


def test_old_cpu():
    """Chat without AVX takes the other half of the program."""
    path = disk("old_cpu")
    model = path.with_suffix(".gguf")
    model.write_bytes(tiny_model.build())
    run("mcopy", "-i", path, model, "::/tiny.gguf")
    log = talk("old_cpu", path, [("chat tiny -i --bench -n 12 -l chat.log", 2), ("Hi", 3), ("exit", 1)], cpu="Nehalem")
    assert "ids: " + "0 " * 11 + "0\n" in log, log


def test_real_model():
    """The kernel's answer is the host tool's. Needs a model in target/models."""
    model = OUT.parent / "models" / "smollm2-135m-q4_k_m.gguf"
    if not model.exists():
        print(f"skip real_model: no {model}")
        return
    path = disk("real_model", 256)
    run("mcopy", "-i", path, model, "::/smol.gguf")
    question = "What is the capital of France?"
    lines = [("chat smol -v -i --bench -n 24 -l chat.log", 8), (question, 12 if KVM else 60), ("exit", 6)]
    log = talk("real_model", path, lines, memory="1G")
    answer = run(OUT / "mindlm", "chat", model, "--ids", "-n", "24", question)
    expected = [line.split(":")[1].strip() for line in answer.splitlines() if line.startswith("ids")][0]
    assert f"ids: {expected}\n" in log, (expected, log)


def test_install():
    """Installs to a second disk, starts from that disk alone, and uninstalls."""
    source, target = disk("source"), gpt_disk("target")
    with Machine(OUT, "install", [*drive(source, "d0"), "-device", "nvme,serial=A,drive=d0", "-device", "ich9-ahci,id=ahci0",
                                  *drive(target, "d1"), "-device", "ide-hd,drive=d1,bus=ahci0.0"]) as m:
        recovery(m)
        command(m, "install", 1.5)
        m.shot("list")
        command(m, "install a check", 2)
        m.shot("check")
        command(m, "install b", 2)
        m.shot("wrong")
        command(m, "install a", 6)
        m.shot("installed")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    image = f"{target}@@{ESP_START * 512}"
    assert "BloodOS" in run("mdir", "-b", "-/", "-i", image)
    installed = [*drive(target, "d1"), "-device", "nvme,serial=B,drive=d1"]
    with Machine(OUT, "installed", installed, variables=OUT / "vm" / "install" / "vars.fd") as m:
        recovery(m)
        m.shot("started")
        command(m, "uninstall a", 3)
        m.shot("uninstalled")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    assert "BOOTX64" not in run("mdir", "-b", "-/", "-i", image)


def stick(name: str) -> Path:
    """A bootable USB stick with a partition table, as people make them."""
    path = gpt_disk(name)
    image = f"{path}@@{ESP_START * 512}"
    run("mmd", "-i", image, "::/EFI", "::/EFI/BOOT", "::/APPS")
    run("mcopy", "-i", image, OUT / "BOOTX64.EFI", "::/EFI/BOOT/BOOTX64.EFI")
    return path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_safe():
    """Started from a stick, the kernel changes no other drive, whatever is typed; `safe off` ends that."""
    path, inner, target = stick("stick"), disk("inner", boot=False), gpt_disk("inner_gpt")
    before = {p: digest(p) for p in (inner, target)}
    usb = ["-device", "qemu-xhci,id=xhci", *drive(path, "d0"), "-device", "usb-storage,bus=xhci.0,drive=d0,bootindex=0"]
    others = [*drive(inner, "d1"), "-device", "nvme,serial=A,drive=d1", "-device", "ich9-ahci,id=ahci0",
              *drive(target, "d2"), "-device", "ide-hd,drive=d2,bus=ahci0.0"]
    with Machine(OUT, "safe", [*usb, *others]) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        m.shot("start")
        for line in ["drives", "ls a:/", "ls b:/", "write a:/new.txt no", "write b:/new.txt no", "rm b:/note.txt", "mkdir b:/sub",
                     "cp b:/note.txt a:/x.txt", "write mine.txt kept"]:
            command(m, line)
        m.shot("refused")
        m.move(40, 40)
        command(m, "clear")
        command(m, "hwtest", 1.5)
        m.shot("hwtest")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    assert {p: digest(p) for p in before} == before, "a protected drive changed"
    image = f"{path}@@{ESP_START * 512}"
    assert run("mtype", "-i", image, "::/mine.txt") == "kept\n"
    report = run("mtype", "-i", image, "::/HWTEST.TXT")
    print(report)
    assert "Keyboard    works: PS/2" in report and "Pointer     works: PS/2" in report, report
    assert report.count("read only") == 2 and report.count("boot drive") >= 1, report
    with Machine(OUT, "safe-recovery", [*usb, *others]) as m:
        recovery(m)
        for line in ["install", "install b", "uninstall b", "safe"]:
            command(m, line, 1.5)
        m.shot("install")
        assert {p: digest(p) for p in before} == before, "a protected drive changed"
        command(m, "safe off")
        command(m, "write a:/new.txt yes", 1)
        command(m, "write b:/new.txt yes", 1)
        m.shot("off")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    listing = run("mdir", "-b", "-i", inner) + run("mdir", "-b", "-i", f"{target}@@{ESP_START * 512}")
    assert "new.txt" in listing, listing


def test_safe_copy():
    """An exact copy of the stick on an internal drive: the kernel cannot tell them apart and writes to neither."""
    path = stick("stick_a")
    copy = OUT / "vm" / "stick_b.img"
    shutil.copyfile(path, copy)
    before = digest(copy)
    usb = ["-device", "qemu-xhci,id=xhci", *drive(path, "d0"), "-device", "usb-storage,bus=xhci.0,drive=d0,bootindex=0,id=stick"]
    with Machine(OUT, "safe-copy", [*usb, *drive(copy, "d1"), "-device", "nvme,serial=A,drive=d1"]) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, "write a:/new.txt no")
        command(m, "write b:/new.txt no")
        m.shot("refused")
        at = len(m.text())
        m.call("device_del", id="stick")
        m.wait("MEM: after hotplug", 20, at)
        command(m, "write a:/new.txt no")
        m.shot("without")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    assert digest(copy) == before, "the copy changed"


def test_editor():
    """Writes a file in the editor, changes it, and leaves without saving."""
    path = disk("editor")
    with Machine(OUT, "editor", [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0"]) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, "write new.txt")
        command(m, "edit new.txt", 1)
        m.type("first line\nthird line")
        m.key("up")
        m.key("end")
        m.type("\nsecond line!")
        m.key("backspace")
        time.sleep(0.3)
        m.shot("typed")
        m.key("ctrl", "s")
        time.sleep(1)
        m.key("esc")
        time.sleep(0.5)
        command(m, "edit note.txt", 1)
        m.type("not kept ")
        m.key("esc")
        time.sleep(0.3)
        m.shot("unsaved")
        m.key("esc")
        time.sleep(0.5)
        command(m, "cat new.txt", 1)
        m.shot("shell")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    assert run("mtype", "-i", path, "::/new.txt").splitlines() == ["first line", "second line", "third line"]
    assert run("mtype", "-i", path, "::/note.txt") == "line one\nline two\n"


def test_mouse():
    """Buttons and menus of the recovery console."""
    path = disk("mouse")
    with Machine(OUT, "mouse", [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0"]) as m:
        recovery(m)
        for name, x in (("drives", 545), ("lang", 619)):
            m.click(x, 730)
            m.shot(name)
        m.click(743, 730)
        m.shot("help")
        m.key("q")
        time.sleep(0.3)
        m.click(639, 33)
        m.shot("home")
        healthy(m)


def test_theme():
    """Every tone of the landscape is where it belongs, also after the theme changed and back."""
    tones = {(5, 100): (35, 20, 43), (990, 240): (52, 31, 61), (1155, 300): (44, 26, 53), (5, 795): (26, 13, 33), (1270, 100): (35, 20, 43)}
    points, landscape = list(tones), list(tones.values())
    path = disk("theme")
    with Machine(OUT, "theme", [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0"]) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)

        def seen(name: str) -> list[tuple[int, int, int]]:
            shot = Image.open(m.shot(name)).convert("RGB")
            assert shot.size == (1280, 800), shot.size
            return [shot.getpixel(point) for point in points]

        assert seen("toon") == landscape, seen("toon")
        command(m, "theme classic")
        assert seen("classic") == [(17, 17, 27)] * len(points), seen("classic")
        command(m, "theme toon")
        assert seen("again") == landscape, seen("again")
        healthy(m)


def test_rotate():
    """The picture turned each way is the upright one of a screen of that shape, turned; it stays so after a restart."""
    path = disk("rotate")
    args = [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0"]
    back = {90: Image.Transpose.ROTATE_90, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_270}
    sky, moon = (35, 20, 43), (52, 31, 61)

    def upright(m: Machine, name: str, degrees: int) -> Image.Image:
        shot = Image.open(m.shot(name)).convert("RGB")
        assert shot.size == (1280, 800), shot.size
        picture = shot.transpose(back[degrees]) if degrees else shot
        picture.save(OUT / "vm" / f"rotate-{name}.png")
        # The moon stands at 80 % of the width and 32 % of the height.
        w, h = picture.size
        assert picture.getpixel((w * 80 // 100, h * 32 // 100)) == moon, (name, "no moon")
        assert picture.getpixel((5, h // 4)) == sky and picture.getpixel((5, h - 5)) == (26, 13, 33), (name, "sky or hills")
        return picture

    def text_rows(picture: Image.Image) -> int:
        """Rows at the left edge of the text that hold something light."""
        part = picture.crop((40, 90, 200, picture.size[1] // 2)).convert("L")
        return sum(max(part.crop((0, y, part.size[0], y + 1)).getdata()) > 150 for y in range(part.size[1]))

    with Machine(OUT, "rotate", args) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, "theme toon")
        command(m, "clear")
        before = upright(m, "before", 0)
        for line, degrees in [("rotate right", 90), ("rotate flip", 270), ("rotate 180", 180), ("rotate left", 90)]:
            command(m, line, 1)
            assert f"SCREEN: turned by {degrees} degrees" in m.text(), m.text()[-500:]
            picture = upright(m, line.replace(" ", "-"), degrees)
            assert picture.size == ((1280, 800) if degrees == 180 else (800, 1280)), picture.size
            assert text_rows(picture) > 5, f"{line}: no text"
        command(m, "rotate 45")
        assert m.text().count("SCREEN: turned") == 4
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    run("fsck.vfat", "-n", path)
    assert run("mtype", "-i", path, "::/SCREEN.CFG") == "90 1280x800\n"
    with Machine(OUT, "rotate-again", args) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        assert "turned by 90 degrees, as kept" in m.text()
        upright(m, "kept", 90)
        command(m, "rotate 0", 1)
        command(m, "clear")
        after = upright(m, "after", 0)
        # All but the header, where the clock and the memory change.
        box = (0, 90, 1280, 700)
        assert before.crop(box).tobytes() == after.crop(box).tobytes(), "upright again, but not the same picture"
        healthy(m)
    # The same stick in a computer with another screen starts upright.
    run("mdel", "-i", path, "::/SCREEN.CFG")
    path.with_suffix(".cfg").write_text("90 800x1280\n")
    run("mcopy", "-i", path, path.with_suffix(".cfg"), "::/SCREEN.CFG")
    with Machine(OUT, "rotate-other", args) as m:
        recovery(m)
        assert "turned by 0 degrees, as kept" in m.text()
        command(m, "rotate right", 1)
        upright(m, "recovery", 90)
        healthy(m)


def test_rotate_panel():
    """A panel built in sideways, 800 by 1280 like the Steam Deck's: `rotate right` makes it a usual broad screen."""
    path = disk("panel")
    args = [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0", "-vga", "none", "-device", "VGA,edid=on,xres=800,yres=1280"]
    with Machine(OUT, "panel", args) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        assert "GOP: mode 800x1280" in m.text(), "the firmware did not take the size"
        command(m, "rotate right", 1)
        command(m, "hwtest", 1)
        picture = Image.open(m.shot("right")).convert("RGB").transpose(Image.Transpose.ROTATE_90)
        picture.save(m.dir / "upright.png")
        assert picture.size == (1280, 800), picture.size
        # The same places as in test_theme: this is the picture of any screen of that size.
        assert [picture.getpixel(p) for p in [(5, 100), (990, 240), (1155, 300), (5, 795)]] == [(35, 20, 43), (52, 31, 61), (44, 26, 53), (26, 13, 33)]
        healthy(m)


def test_pictures():
    """Takes the pictures for docs/screenshots: the start, the shell and the recovery console."""
    path = disk("pictures")
    for name in ("Доповідь про форк.txt", "a rather long file name.txt"):
        run("mcopy", "-i", path, path.with_suffix(".txt"), f"::/{name}")
    args = [*drive(path, "d0"), "-device", "nvme,serial=BLOODOS,drive=d0"]
    with Machine(OUT, "pictures", args) as m:
        m.wait("BOOT: journal enabled")
        for step in range(24):
            m.shot(f"boot{step:02}")
            if "BOOT: terminal ready" in m.text():
                break
            time.sleep(0.15)
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, "help", 1)
        m.shot("terminal")
        command(m, "clear")
        command(m, "ls", 1)
        m.shot("fs")
        command(m, "clear")
        command(m, "about", 1)
        m.shot("about")
        healthy(m)
    with Machine(OUT, "pictures-home", args) as m:
        recovery(m)
        m.shot("home")
        healthy(m)


def test_usb_input():
    """Keyboard and mouse on USB only, on xHCI."""
    path = disk("usbinput")
    args = ["-device", "qemu-xhci,id=xhci", "-device", "usb-kbd,bus=xhci.0", "-device", "usb-mouse,bus=xhci.0",
            *drive(path, "d0"), "-device", "nvme,serial=BLOODOS,drive=d0"]
    with Machine(OUT, "usbinput", args) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        m.type("m\t")
        m.shot("choices")
        m.key("backspace")
        command(m, "MKD\ttyped")
        m.move(80, 40)
        time.sleep(0.3)
        m.shot("usb")
        m.wait("INPUT: mouse dx", 10)
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    assert "typed" in run("mdir", "-b", "-i", path).lower()


def test_hotplug():
    path, extra = disk("hotplug"), disk("plugged", boot=False)
    args = ["-device", "qemu-xhci,id=xhci", *drive(path, "d0"), "-device", "nvme,serial=BLOODOS,drive=d0", *drive(extra, "d1")]
    with Machine(OUT, "hotplug", args) as m:
        m.wait("USER: prompt")
        at = len(m.text())
        m.call("device_add", driver="usb-storage", bus="xhci.0", drive="d1", id="stick")
        m.wait("MEM: after hotplug", 20, at)
        time.sleep(1)
        m.shot("attached")
        at = len(m.text())
        m.call("device_del", id="stick")
        m.wait("MEM: after hotplug", 20, at)
        time.sleep(1)
        m.shot("removed")
        healthy(m)


def test_silent_hub():
    """A hub that stops answering must not hold up the keyboard: every letter arrives, once and soon."""
    path = disk("silenthub")
    hub = UsbPeer(OUT / "vm", "hub")
    args = ["-device", "qemu-xhci,id=xhci", "-device", "usb-kbd,bus=xhci.0", *hub.arguments(),
            *drive(path, "d0"), "-device", "nvme,serial=BLOODOS,drive=d0"]
    with Machine(OUT, "silenthub", args) as m:
        m.wait("BOOT: journal enabled")
        hub.plug()
        m.wait("USER: prompt")
        assert "class 0x09" in m.text(), "the hub was not found"
        hub.silent = True
        time.sleep(3)
        names = ["reboot", "balloon", "kraplia"]
        started = time.monotonic()
        for name in names:
            m.type(f"mkdir {name}\n")
            time.sleep(0.3)
        print(f"     typed in {time.monotonic() - started:.1f} s, {hub.unanswered} request(s) without an answer")
        time.sleep(1)
        m.shot("typed")
        command(m, "hwtest", 2)
        m.shot("hwtest")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(60)
    waits = [int(line.split()[-2]) for line in m.text().splitlines() if line.startswith("PACE: USB ports")]
    assert max(waits, default=0) < 500, waits
    listing = run("mdir", "-b", "-i", path).lower().split()
    assert all(f"::/{name}/" in listing for name in names), listing


def test_slow_stick():
    """The boot stick does not answer while the kernel looks for drives, as some do. It is found a little later, and
    what was typed in the meantime is not lost, although every try holds up the kernel for half a second."""
    path = stick("slowstick")
    script = UsbPeer(OUT / "vm", "disk", image=path)
    args = ["-device", "qemu-xhci,id=xhci", "-device", "usb-kbd,bus=xhci.0", *script.arguments()]
    letters = "abcdefghijklmnopqrstuvwxyz0123456789"
    with Machine(OUT, "slowstick", args) as m:
        script.plug()
        m.wait("BOOT: journal enabled", 120)
        script.silent = True
        m.wait("USER: prompt", 90)
        assert script.unanswered, "nobody asked the drive"
        m.type(f"write typed.txt {letters}")
        m.shot("without")
        script.silent = False
        m.wait("started from USB 1: Verdict.BootOnly", 30)
        time.sleep(3)
        m.shot("found")
        command(m, "", 2)
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(60)
    image = f"{path}@@{ESP_START * 512}"
    typed = run("mtype", "-i", image, "::/typed.txt").strip()
    assert typed == letters, typed
    assert "SAFE:" in run("mtype", "-i", image, "::/BOOT.LOG")


def tired_stick(name: str, pauses: tuple[float, float], ids: tuple[int, int] = (0x1209, 0x0001)) -> str:
    """Starts from a scripted stick that needs `pauses` from the kernel on, and returns the kernel's log from it."""
    path = stick(name)
    script = UsbPeer(OUT / "vm" / name, "disk", image=path, ids=ids)
    args = ["-device", "qemu-xhci,id=xhci", "-device", "usb-kbd,bus=xhci.0", *script.arguments()]
    with Machine(OUT, name, args) as m:
        script.plug()
        m.wait("BOOT: journal enabled", 120)
        script.pauses = pauses
        m.wait("USER: prompt", 90)
        m.wait("Verdict.BootOnly", 30)
        command(m, "hwtest", 3)
        m.shot("hwtest")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(60)
    return run("mtype", "-i", f"{path}@@{ESP_START * 512}", "::/BOOT.LOG")


def test_tired_stick():
    """A Silicon Motion stick needs pauses while it is set up, or it stops answering. Linux knows it by its number;
    this one failed on two real computers."""
    log = tired_stick("tiredstick", (1.9, 0.18), (0x090C, 0x1000))
    assert "SAFE:" in log and "pid 0x1000" in log


def test_unknown_tired_stick():
    """Any other stick that stops answering while it is set up gets more time at the next try."""
    log = tired_stick("unknowntired", (0.4, 0.18))
    assert "SAFE:" in log and "pid 0x0001" in log


def test_dead_stick():
    """A boot stick that never gets through its setup: the system starts without it, stays usable, and `hwtest` names
    the stick and the step, as no file can be saved then."""
    path = stick("deadstick")
    script = UsbPeer(OUT / "vm" / "deadstick", "disk", image=path, ids=(0x090C, 0x1000))
    args = ["-device", "qemu-xhci,id=xhci", "-device", "usb-kbd,bus=xhci.0", *script.arguments()]
    with Machine(OUT, "deadstick", args) as m:
        script.plug()
        m.wait("BOOT: journal enabled", 120)
        script.pauses = (99, 99)
        m.wait("USER: prompt", 90)
        m.wait("giving up after 5 attempt(s)", 60)
        command(m, "hwtest", 3)
        m.shot("hwtest")
        healthy(m)


def test_foreign_volumes():
    """exFAT can be written, NTFS only read."""
    path, exfat, ntfs = disk("system"), disk("exfat", kind="exfat", boot=False), disk("ntfs", kind="ntfs", boot=False)
    args = [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0", "-device", "ich9-ahci,id=ahci0",
            *drive(exfat, "d1"), "-device", "ide-hd,drive=d1,bus=ahci0.0",
            *drive(ntfs, "d2"), "-device", "ide-hd,drive=d2,bus=ahci0.1"]
    with Machine(OUT, "volumes", args) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, "drives", 1.5)
        m.shot("drives")
        for letter in "ABC":
            command(m, f"ls {letter}:/", 1)
            m.shot(f"ls{letter}")
        healthy(m)


def test_recovery():
    """F11 during boot opens the recovery console with its dashboard."""
    path = disk("recovery")
    with Machine(OUT, "recovery", [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0"]) as m:
        m.wait("BOOT: input drivers ready")
        time.sleep(0.5)
        m.key("f11")
        m.wait("recovery requested by F11", 10)
        m.wait("BOOT: terminal ready")
        time.sleep(1)
        m.shot("dashboard")
        for line in ["help", "drives", "mem", "ls"]:
            command(m, line, 1)
            m.shot(line)
        command(m, "cat note.txt", 1)
        m.shot("cat")
        healthy(m)


USB_NET = ["-device", "qemu-xhci,id=xhci", "-device", "usb-net,bus=xhci.0,netdev=n0,mac=52:54:00:12:34:56,id=net"]
PAGE = b"<html><head><title>Blood OS test page</title></head><body><h1>It works</h1><p>This came over the &lt;network&gt;.</p></body></html>"


def test_net():
    """Pages from a real web server, through QEMU's own network."""
    big = bytes(random.Random(1).randbytes(3_000_000))
    asked = []

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            asked.append(self.path)
            body = {"/": PAGE, "/big": big, "/slow": b"-"}.get(self.path)
            self.send_response(200 if body else 404)
            self.send_header("Content-Type", "text/html" if self.path == "/" else "application/octet-stream")
            if self.path == "/big":
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                for at in range(0, len(big), 70_000):
                    piece = big[at:at + 70_000]
                    self.wfile.write(b"%x\r\n" % len(piece) + piece + b"\r\n")
                self.wfile.write(b"0\r\n\r\n")
            elif self.path == "/slow":
                self.send_header("Content-Length", "10000000")
                self.end_headers()
                try:
                    for _ in range(100):
                        self.wfile.write(bytes(100_000))
                        time.sleep(0.1)
                except OSError:
                    pass
            else:
                self.send_header("Content-Length", str(len(body or b"gone")))
                self.end_headers()
                self.wfile.write(body or b"gone")

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    place = f"http://10.0.2.2:{server.server_address[1]}"
    path = disk("net")
    with Machine(OUT, "net", [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0", "-netdev", "user,id=n0", *USB_NET]) as m:
        m.wait("USER: prompt")
        time.sleep(0.5)
        command(m, f"get {place}/")
        assert not asked and "NET: on" not in m.text(), "the network was used before it was turned on"
        command(m, "net on", 2)
        m.wait("NET: on", 5)
        command(m, "ping 10.0.2.2", 1.5)
        command(m, f"get {place}/", 1.5)
        m.shot("page")
        command(m, "clear")
        command(m, f"get {place}/big big.bin", 1)
        deadline = time.monotonic() + 30
        while m.text().count("exited") < 5 and time.monotonic() < deadline:
            time.sleep(0.2)
        command(m, f"get {place}/none none.txt", 1.5)
        command(m, f"get {place}/ note.txt", 1)
        command(m, "get https://10.0.2.2/")
        command(m, "get http://10.0.2.2:1/", 1.5)
        command(m, "hwtest", 1.5)
        m.shot("files")
        command(m, "net off", 1)
        before = len(asked)
        command(m, f"get {place}/", 1)
        assert len(asked) == before, "the network was used after it was turned off"
        command(m, "net on", 2)
        command(m, f"get {place}/ page.txt -y", 1.5)
        exits = m.text().count("exited")
        command(m, f"get {place}/slow slow.bin", 3)
        assert m.text().count("exited") == exits, "the slow page ended too early"
        m.call("device_del", id="net")
        m.wait("NET: adapter removed", 10)
        time.sleep(1.5)
        assert m.text().count("exited") == exits + 1, "the download did not notice that the adapter is gone"
        command(m, "net")
        m.shot("unplugged")
        healthy(m)
        command(m, "shutdown", 0)
        m.process.wait(20)
    server.shutdown()
    run("fsck.vfat", "-n", path)
    assert asked == ["/", "/big", "/none", "/", "/slow"], asked
    copy = path.with_suffix(".copy")
    for name, body in [("big.bin", big), ("page.txt", PAGE), ("note.txt", b"line one\nline two\n")]:
        copy.unlink(missing_ok=True)
        run("mcopy", "-i", path, f"::/{name}", copy)
        assert copy.read_bytes() == body, f"{name} is not what the server sent"
    files = run("mdir", "-b", "-i", path).lower()
    assert "none.txt" not in files and "slow.bin" not in files, files


def test_net_hostile():
    """A network that loses, repeats, reorders, damages and forges packets."""
    big = bytes(random.Random(2).randbytes(400_000))
    pages = {"/": b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n\r\n" + PAGE,
             "/big": b"HTTP/1.1 200 OK\r\nContent-Length: 400000\r\n\r\n" + big,
             "/junk": random.Random(3).randbytes(5000)}
    path = disk("net_hostile")
    peer = Peer(OUT / "vm" / "net_hostile_peer", pages, hostile=True)
    with Machine(OUT, "net_hostile", [*drive(path, "d0"), "-device", "nvme,serial=A,drive=d0", *peer.arguments(), *USB_NET]) as m:
        m.wait("USER: prompt")
        time.sleep(1)
        assert peer.frames == 0, f"the system sent something by itself: {peer.kinds}"
        command(m, "net on", 4)
        command(m, "ping page.test", 5)
        # Between commands nothing answers, whoever asks.
        quiet = peer.frames
        for _ in range(100):
            peer.put(b"\xff" * 6 + MAC + b"\x08\x06" + struct.pack(">HHBBH", 1, 0x0800, 6, 4, 1) + MAC + bytes([10, 9, 8, 1]) + b"\0" * 6 + bytes([10, 9, 8, 77]))
        time.sleep(0.5)
        assert peer.frames == quiet, "the system answered while no command was running"
        exits = m.text().count("exited")
        command(m, "get page.test/big big.bin", 1)
        deadline = time.monotonic() + 40
        while m.text().count("exited") == exits and time.monotonic() < deadline:
            time.sleep(0.2)
        command(m, "get page.test/", 4)
        command(m, "get page.test/junk", 3)
        command(m, "get nobody.test/", 3)
        command(m, "echo still here")
        m.shot("end")
        healthy(m)
        assert "0x65" not in m.text() and "fault" not in m.text().split("USER: prompt")[-1], "a program was stopped by a packet"
        command(m, "shutdown", 0)
        m.process.wait(20)
    peer.close()
    assert "/big" in peer.requests and "/junk" in peer.requests, peer.requests
    copy = path.with_suffix(".copy")
    copy.unlink(missing_ok=True)
    run("mcopy", "-i", path, "::/big.bin", copy)
    assert copy.read_bytes() == big, "the file is damaged"


def main() -> int:
    wanted = sys.argv[2:]
    failed = 0
    for name, test in [(n[5:], f) for n, f in globals().items() if n.startswith("test_")]:
        if wanted and name not in wanted:
            continue
        try:
            test()
            print(f"ok   {name}", flush=True)
        except (AssertionError, RuntimeError, subprocess.SubprocessError) as err:
            failed += 1
            detail = getattr(err, "stdout", None) or ""
            print(f"FAIL {name}: {err}\n{detail}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
