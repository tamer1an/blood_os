"""Use the kernel as a person would, on every kind of disk, keyboard and mouse QEMU has."""
import subprocess
import sys
import time
from pathlib import Path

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
        run("mkfs.vfat", "-F", "32", "-n", "MINDOS", path)
        (path.with_suffix(".txt")).write_text("line one\nline two\n")
        run("mcopy", "-i", path, path.with_suffix(".txt"), "::/note.txt")
    if boot:
        run("mmd", "-i", path, "::/EFI", "::/EFI/BOOT")
        run("mcopy", "-i", path, OUT / "BOOTX64.EFI", "::/EFI/BOOT/BOOTX64.EFI")
        run("mmd", "-i", path, "::/APPS")
        for name in PROGRAMS:
            run("mcopy", "-i", path, OUT / "user" / f"{name}.elf", f"::/APPS/{name.upper()}.MXE")
    return path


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
    files_survive("nvme", [*drive(path, "d0"), "-device", "nvme,serial=MINDOS,drive=d0"], path)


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
        for line in ["lang uk", "theme classic", "info", "lang en", "theme hud", "about", "cp none.txt x.txt",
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
    assert run("mtype", "-i", path, "::/USER.TXT") == "mind os file io\n"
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
    assert log.startswith("MINDOS CHAT LOG\napp: chat 0.1.11\n"), log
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
    """The kernel's answer is the host tool's. Needs a model in target/blood/models."""
    model = OUT / "models" / "smollm2-135m-q4_k_m.gguf"
    if not model.exists():
        print(f"skip real_model: no {model}")
        return
    path = disk("real_model", 256)
    run("mcopy", "-i", path, model, "::/smol.gguf")
    question = "What is the capital of France?"
    lines = [("chat smol -v -i --bench -n 24 -l chat.log", 8), (question, 12 if KVM else 60), ("exit", 6)]
    log = talk("real_model", path, lines, memory="1G")
    answer = run(OUT / "mindlm", "chat", model, "-n", "24", question)
    expected = [line.split(":")[1].strip() for line in answer.splitlines() if line.startswith("ids")][0]
    assert f"ids: {expected}\n" in log, (expected, log)


def test_usb_input():
    """Keyboard and mouse on USB only, on xHCI."""
    path = disk("usbinput")
    args = ["-device", "qemu-xhci,id=xhci", "-device", "usb-kbd,bus=xhci.0", "-device", "usb-mouse,bus=xhci.0",
            *drive(path, "d0"), "-device", "nvme,serial=MINDOS,drive=d0"]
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
    args = ["-device", "qemu-xhci,id=xhci", *drive(path, "d0"), "-device", "nvme,serial=MINDOS,drive=d0", *drive(extra, "d1")]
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
