"""Boot the Blood kernel under QEMU/OVMF and check what it reports on the serial port."""
import shutil
import subprocess
import sys
import time
from pathlib import Path

OVMF = Path("/usr/share/OVMF")
EXPECTED = ["blood_os: UEFI stage start", "SMP: 3 of 3", "ring 3 smoke test passed", "BOOT: terminal ready", "USER: session started"]
FATAL = ["[rt] halted", "blood trap", "PANIC:", "unhandled CPU exception", "smoke test FAILED"]
TIMEOUT = 90


def main() -> int:
    out = Path(sys.argv[1])
    esp = out / "esp" / "EFI" / "BOOT"
    esp.mkdir(parents=True, exist_ok=True)
    shutil.copy2(out / "BOOTX64.EFI", esp / "BOOTX64.EFI")
    shutil.copy2(OVMF / "OVMF_VARS_4M.fd", out / "vars.fd")
    log = out / "serial.log"
    log.write_bytes(b"")
    command = [
        "qemu-system-x86_64", "-m", "256M", "-cpu", "max", "-smp", "4", "-display", "none", "-net", "none",
        "-no-reboot", "-serial", f"file:{log}",
        "-drive", f"if=pflash,format=raw,readonly=on,file={OVMF / 'OVMF_CODE_4M.fd'}",
        "-drive", f"if=pflash,format=raw,file={out / 'vars.fd'}",
        "-drive", f"format=raw,file=fat:rw:{out / 'esp'}",
    ]
    if Path("/dev/kvm").exists():
        command += ["-enable-kvm"]
    qemu = subprocess.Popen(command)
    try:
        deadline = time.monotonic() + TIMEOUT
        while time.monotonic() < deadline and qemu.poll() is None:
            text = log.read_text("utf-8", "replace")
            if any(mark in text for mark in FATAL) or all(mark in text for mark in EXPECTED):
                break
            time.sleep(0.2)
    finally:
        qemu.kill()
        qemu.wait()
    text = log.read_text("utf-8", "replace")
    bad = [mark for mark in FATAL if mark in text]
    missing = [mark for mark in EXPECTED if mark not in text]
    if bad or missing:
        print(f"boot test FAILED: missing={missing} fatal={bad}\n{text[-3000:]}")
        return 1
    print("boot test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
