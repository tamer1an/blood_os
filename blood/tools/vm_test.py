"""Use the kernel as a person would, on every kind of disk, keyboard and mouse QEMU has."""
import hashlib
import shutil
import struct
import subprocess
import sys
import time
import uuid
import zlib
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import test_model as tiny_model
from vm import KVM, Machine

OUT = Path(sys.argv[1])
PROGRAMS = ["hello", "session", "chat"]
FATAL = ["[rt] halted", "blood trap", "PANIC:", "unhandled CPU exception", "smoke test FAILED"]


def run(*command) -> str:
    return subprocess.run([str(part) for part in command], check=True, capture_output=True, text=True).stdout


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
        command(m, "mkdir typed")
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
