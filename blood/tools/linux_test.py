"""Linux inside Blood OS. Needs /dev/kvm with nested virtualisation: the processor's VT-x has to reach the guest."""
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
from scripts.config import ProjectConfig
from scripts.mkfat_image import build_disk_image, release_files, room_for
from scripts.modules import select
from vm import KVM, Machine

OUT = Path(sys.argv[1])
GUEST = ROOT / "target" / "linux"


def run(*command):
    subprocess.run([str(part) for part in command], check=True, capture_output=True)


def stick(name: str, files: dict[str, Path], megabytes: int = 256) -> Path:
    path = OUT / "vm" / f"{name}.img"
    path.parent.mkdir(exist_ok=True)
    path.unlink(missing_ok=True)
    with open(path, "wb") as file:
        file.truncate(megabytes << 20)
    run("mkfs.vfat", "-F", "32", "-n", "BLOODOS", path)
    run("mmd", "-i", path, "::/EFI", "::/EFI/BOOT", "::/LINUX")
    run("mcopy", "-i", path, OUT / "BOOTX64.EFI", "::/EFI/BOOT/BOOTX64.EFI")
    for name_, source in files.items():
        run("mcopy", "-i", path, source, f"::/LINUX/{name_}")
    return path


def machine(name: str, path: Path, cpu: str = "host", memory: str = "2G", more: tuple = ()) -> Machine:
    return Machine(OUT, name, ["-drive", f"if=none,id=d,format=raw,file={path}", "-device", "ahci,id=ahci",
                               "-device", "ide-hd,drive=d,bus=ahci.0,bootindex=0", *more], memory=memory, cpu=cpu)


def ready(m: Machine):
    m.wait("USER: prompt", 60)
    time.sleep(1)


ROUNDS = int(os.environ.get("ROUNDS", "8"))
SYSTEM = {name: GUEST / name for name in ("VMLINUZ", "BASE.SQF", "DATA.IMG", "LADYBIRD.SQF")}


def up(m: Machine, seconds: float = 120) -> int:
    ready(m)
    m.type("linux\n")
    return m.wait("VM: linux state 2", seconds)


def guest(m: Machine, line: str, mark: str, seconds: float = 40) -> str:
    """Runs a command in Linux and returns what it wrote, which goes to the guest's console and from there to the serial port."""
    start = len(m.text())
    m.type(f"linux ({line}) 2>&1 | sudo tee /dev/ttyS0\n")
    end = m.wait(mark, seconds, start)
    # Keys before the prompt are lost.
    m.wait("USER: prompt", 20, end)
    time.sleep(0.3)
    return m.text()[start:end]


def naps(m: Machine) -> int:
    """Milliseconds that 100 naps of one millisecond take in Linux while another program of it is busy: the best of three
    rounds, as a busy computer around it only adds to them."""
    line = ("bash -c 'while :; do :; done & p=$!; exec 3<> <(:); for r in 1 2 3; do a=${EPOCHREALTIME/./}; for i in {1..100}; do "
            "read -t 0.001 -u 3; done; echo slept $(((${EPOCHREALTIME/./}-a)/1000)) ms; done; kill $p; echo end.'")
    return min(map(int, re.findall(r"slept (\d+) ms", guest(m, line, "end.", 120))))


def new_password(m: Machine) -> str:
    """A password the test knows; the shown one is only on the screen."""
    guest(m, "echo PW=$(sudo node /opt/bloodos/account.js)", "PW=")
    time.sleep(1)
    return re.findall(r"PW=([a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4})", m.text())[-1]


def sign_in(m: Machine, password: str):
    m.type("admin\t" + password + "\n")


def blue(path: Path, box: tuple[int, int, int, int]) -> int:
    """How much of Home Assistant's blue is in a part of the picture."""
    part = Image.open(path).convert("RGB").crop(box)
    return sum(count for count, (r, g, b) in part.getcolors(1 << 21) if r < 60 and 120 < g < 190 and 170 < b < 255)


def home_page(m: Machine, name: str, signed_in: bool, seconds: float = 120) -> Path:
    """Waits for Home Assistant: its sign-in has a broad blue button in the middle, its first page none there."""
    end = time.monotonic() + seconds
    while True:
        path = m.shot(name)
        button = blue(path, (440, 250, 840, 750)) > 4000
        if button != signed_in and colours(path) > 30:
            # Once more, as the page in between is neither.
            time.sleep(3)
            path = m.shot(name)
            if (blue(path, (440, 250, 840, 750)) > 4000) != signed_in and colours(path) > 30:
                return path
        if time.monotonic() > end:
            raise RuntimeError(f"not the expected page of Home Assistant, see {path}")
        time.sleep(1)


def colours(path: Path) -> int:
    """How many colours a picture has; a page that is only black or one tone is not there yet."""
    return len(Image.open(path).convert("RGB").resize((320, 200)).getcolors(1 << 20))


def browser(m: Machine, name: str, seconds: float = 90) -> Path:
    """Waits until the sign-in page is there: Node-RED's red in the middle of the left half of its window."""
    end = time.monotonic() + seconds
    while True:
        path = m.shot(name)
        pixels = Image.open(path).convert("RGB")
        if sum(1 for x in range(400, 600, 10) for y in range(300, 500, 10) if pixels.getpixel((x, y)) == (143, 0, 0)) > 100:
            return path
        if time.monotonic() > end:
            raise RuntimeError(f"no sign-in page, see {path}")
        time.sleep(1)


def editor(m: Machine, name: str, seconds: float = 60) -> Path:
    """Waits until the page behind the sign-in is there: white where the dialogue and its grey were."""
    end = time.monotonic() + seconds
    while True:
        path = m.shot(name)
        pixels = Image.open(path).convert("RGB")
        if all(min(pixels.getpixel((x, 700))) > 225 for x in range(400, 900, 50)):
            return path
        if time.monotonic() > end:
            raise RuntimeError(f"the editor did not open, see {path}")
        time.sleep(1)


def signs_in(name: str, files: dict[str, Path], megabytes: int):
    with machine(name, stick(name, files, megabytes)) as m:
        up(m)
        password = new_password(m)
        m.type("linux\n")
        browser(m, "sign-in")
        sign_in(m, "wrong")
        time.sleep(4)
        browser(m, "wrong")
        for _ in range(8):
            m.key("backspace")
        m.type(password + "\n")
        editor(m, "editor")
        m.key("ctrl", "alt", "b")
        out = guest(m, "uname -sr; node -v; echo done.", "done.")
        assert "6.18.71-bloodos" in out and "v24." in out, out


def test_start():
    """Linux runs commands, and Node-RED is on its screen in Ladybird, for whoever knows the password."""
    signs_in("linux-start", SYSTEM, 1400)


def turned_page(m: Machine, name: str, back, size: tuple[int, int], seconds: float = 90) -> Image.Image:
    """Waits for the sign-in page on a turned screen, and returns it upright: Node-RED's red, left of or above the middle."""
    end = time.monotonic() + seconds
    while True:
        picture = Image.open(m.shot(name)).convert("RGB")
        picture = picture.transpose(back) if back else picture
        assert picture.size == size, picture.size
        reds = [(x, y) for x in range(0, size[0], 10) for y in range(0, size[1], 10) if picture.getpixel((x, y)) == (143, 0, 0)]
        if len(reds) > 100:
            picture.save(m.dir / f"{name}-upright.png")
            return picture
        if time.monotonic() > end:
            raise RuntimeError(f"no sign-in page, see {name}")
        time.sleep(1)


def same(a: Image.Image, b: Image.Image) -> float:
    """The share of equal pixels; a clock and a text cursor may differ."""
    pairs = list(zip(a.resize((320, 320), 0).getdata(), b.resize((320, 320), 0).getdata()))
    return sum(x == y for x, y in pairs) / len(pairs)


def test_turned_flip():
    """The picture of a running Linux is turned with everything else."""
    with machine("linux-flip", stick("linux-flip", SYSTEM, 1400)) as m:
        up(m)
        m.type("linux\n")
        plain = turned_page(m, "plain", None, (1280, 800))
        m.key("ctrl", "alt", "b")
        time.sleep(1)
        m.type("rotate flip\n")
        m.wait("SCREEN: turned by 180")
        time.sleep(1)
        m.type("linux\n")
        flipped = turned_page(m, "flipped", Image.Transpose.ROTATE_180, (1280, 800))
        assert same(plain, flipped) > 0.98, same(plain, flipped)
        # What changes now arrives turned, too.
        m.type("somebody")
        time.sleep(3)
        typed = Image.open(m.shot("typed")).convert("RGB").transpose(Image.Transpose.ROTATE_180)
        assert 0.9 < same(flipped, typed) < 1, same(flipped, typed)


def test_turned_right():
    """Linux started on a screen on its side takes that shape, and is cut, not garbled, when the picture is turned back."""
    with machine("linux-right", stick("linux-right", SYSTEM, 1400)) as m:
        ready(m)
        m.type("rotate right\n")
        m.wait("SCREEN: turned by 90")
        time.sleep(1)
        up(m)
        m.type("linux\n")
        turned_page(m, "right", Image.Transpose.ROTATE_90, (800, 1280))
        m.key("ctrl", "alt", "b")
        time.sleep(1)
        m.type("rotate 0\n")
        m.wait("SCREEN: turned by 0")
        time.sleep(1)
        m.type("linux\n")
        time.sleep(3)
        # Linux keeps its shape until its next start; beside it the screen is black.
        cut = Image.open(m.shot("cut")).convert("RGB")
        assert cut.crop((820, 0, 1280, 800)).getcolors() == [(460 * 800, (0, 0, 0))], "something old beside the picture"
        assert len(cut.crop((0, 0, 800, 800)).getcolors(1 << 20)) > 10


def test_chromium():
    signs_in("linux-chromium", SYSTEM | {"CHROMIUM.SQF": GUEST / "CHROMIUM.SQF"}, 1600)


def test_lan():
    """Linux on the network; linux/check/run looks at it from outside. Only Node-RED's port is open, and a flow survives."""
    net = ("-netdev", "user,id=n0,hostfwd=tcp:127.0.0.1:18800-:1880,hostfwd=tcp:127.0.0.1:18801-:8000", "-device", "qemu-xhci,id=xhci",
           "-device", "usb-net,bus=xhci.0,netdev=n0,mac=52:54:00:12:34:56")
    web = OUT / "vm" / "linux-web"
    with machine("linux-lan", stick("linux-lan", SYSTEM, 1400), more=net) as m:
        ready(m)
        m.type("linux start lan\n")
        m.wait("VM: linux state 2", 120)
        password = new_password(m)
        out = guest(m, "ip -4 addr show eth0; curl -sI https://deb.debian.org | head -1; echo done.", "done.")
        print(out)
        assert "10.0.2.15" in out, "no address"
        # A second service inside must stay inside.
        out = guest(m, "busybox httpd -p 8000 -h /etc; sleep 1; curl -s localhost:8000/hostname; echo done.", "done.")
        assert "bloodos-linux" in out, out
        with socket.socket() as other:
            other.settimeout(4)
            other.connect(("127.0.0.1", 18801))
            other.send(b"GET / HTTP/1.0\r\n\r\n")
            try:
                assert other.recv(10) == b"", "another port is open"
            except (TimeoutError, ConnectionResetError):
                pass
        (web / "password").write_text(password)
        result = web / "result"
        end = time.monotonic() + 300
        while not result.exists() and time.monotonic() < end:
            time.sleep(1)
        m.shot("screen")
        assert result.read_text() == "ok\n"
        start = len(m.text())
        m.type("linux stop\n")
        m.wait("VM: the guest is gone", 40, start)
        time.sleep(1)
        m.type("linux\n")
        m.wait("VM: linux state 2", 120, start)
        time.sleep(1)
        m.key("ctrl", "alt", "b")
        out = guest(m, "curl -s localhost:1880/hello; echo; ss -ltn; echo done.", "done.")
        assert "hello 42" in out and "127.0.0.1:1880" in out and "0.0.0.0:1880" not in out, out


HOME = SYSTEM | {"CHROMIUM.SQF": GUEST / "CHROMIUM.SQF", "HOME.SQF": GUEST / "HOME.SQF"}


def test_home():
    """Home Assistant on the guest's screen: a wrong password, the right one, and the lock of Blood OS, twice, as its
    browser stays signed in by itself."""
    with machine("linux-home", stick("linux-home", HOME, 3000), memory="5G") as m:
        begun = time.monotonic()
        up(m, 300)
        print(f"Home Assistant answers after {time.monotonic() - begun:.0f} s")
        password = new_password(m)
        m.type("linux\n")
        home_page(m, "sign-in", False, 180)
        sign_in(m, "wrong")
        time.sleep(6)
        home_page(m, "wrong", False)
        # After a wrong password no field has the cursor; on a new page the first one has.
        m.key("f5")
        time.sleep(3)
        home_page(m, "sign-in", False)
        sign_in(m, password)
        home_page(m, "open", True)
        time.sleep(20)
        # Five entries of its own, then Grocy's and Node-RED's. Once they were missing when the computer had no network.
        sidebar = Image.open(m.shot("open-later")).convert("RGB")
        for row in (369, 413):
            assert len(sidebar.crop((50, row, 200, row + 44)).getcolors()) > 4, "the apps are not in the sidebar, see open-later.png"
        m.key("ctrl", "alt", "b")
        print(guest(m, "free -m; df -h / | tail -1; ps -eo user,rss,comm --sort=-rss | head -8; echo done.", "done."))
        m.type("login on\n")
        time.sleep(1.5)
        for turn in ("first", "second"):
            start = len(m.text())
            m.type("reboot\n")
            start = m.wait("VM: the guest is gone", 60, start)
            start = m.wait("BOOT: locked until the sign-in", 60, start)
            m.wait("VM: linux state 2", 300, start)
            home_page(m, f"locked-{turn}", False, 180)
            m.key("ctrl", "alt", "b")
            time.sleep(1)
            assert "VM: signed in" not in m.text()[start:], "open without a password"
            # The first field has the cursor.
            sign_in(m, password)
            m.wait("VM: signed in", 60, start)
            time.sleep(2)
            m.shot(f"opened-{turn}")
            assert "open" in guest(m, "echo open; echo done.", "done.")


def test_home_broken():
    """A mistake in the user's configuration: Home Assistant answers then, but knows no password. After four minutes
    Node-RED's sign-in is there instead, and opens Blood OS."""
    with machine("linux-broken", stick("linux-broken", HOME, 3000), memory="5G") as m:
        up(m, 300)
        password = new_password(m)
        guest(m, "echo - oops | sudo tee -a /var/lib/homeassistant/configuration.yaml; echo done.", "done.")
        m.type("login on\n")
        time.sleep(1.5)
        start = len(m.text())
        m.type("reboot\n")
        start = m.wait("BOOT: locked until the sign-in", 90, start)
        m.wait("VM: linux state 2", 400, start)
        browser(m, "node-red")
        sign_in(m, password)
        m.wait("VM: signed in", 60, start)


def test_home_lan():
    """Home Assistant on the network; linux/check/run home looks at it from outside, before and after a restart of Linux."""
    net = ("-netdev", "user,id=n0,hostfwd=tcp:127.0.0.1:18823-:8123,hostfwd=tcp:127.0.0.1:18800-:1880,hostfwd=tcp:127.0.0.1:18899-:8099",
           "-device", "qemu-xhci,id=xhci", "-device", "usb-net,bus=xhci.0,netdev=n0,mac=52:54:00:12:34:56")
    web = OUT / "vm" / "linux-web"
    with machine("linux-home-lan", stick("linux-home-lan", HOME, 3000), memory="5G", more=net) as m:
        ready(m)
        password = None
        for turn in ("first", "second"):
            start = len(m.text())
            m.type("linux start lan\n")
            m.wait("VM: linux state 2", 300, start)
            time.sleep(1)
            if password is None:
                password = new_password(m)
                (web / "password.new").write_text(password)
                (web / "password.new").rename(web / "password")
            else:
                (web / "again").write_text("go")
            result = web / f"result-{turn}"
            end = time.monotonic() + 600
            while not result.exists() and time.monotonic() < end:
                time.sleep(1)
            m.shot(f"screen-{turn}")
            assert result.exists() and result.read_text() == "ok\n", f"{turn} look from outside"
            if turn == "second":
                # Without a new password to show, Linux's screen came up by itself.
                m.key("ctrl", "alt", "b")
                time.sleep(1)
            start = len(m.text())
            m.type("linux stop\n")
            m.wait("VM: the guest is gone", 90, start)
            time.sleep(1)


def test_early():
    """Linux that stands still or crashes before it is ready: another try while the screen is locked, and an end after three."""
    with machine("linux-early", stick("linux-early", SYSTEM, 1400)) as m:
        up(m)
        password = new_password(m)
        guest(m, "echo '[ -e /still ] && rm /still && sync && sleep 9999' | sudo tee /opt/bloodos/still; "
                 "sudo sed -i '/nft -f/i . /opt/bloodos/still' /opt/bloodos/rc; echo done.", "done.")
        # /opt/bloodos/rc runs before the agent. It crashes as often as there are files /crash-*.
        guest(m, "echo 'for f in /crash-*; do [ -e $f ] && rm $f && sync && echo c > /proc/sysrq-trigger; done' | sudo tee /opt/bloodos/early; echo done.", "done.")
        guest(m, "sudo sed -i '/nft -f/i . /opt/bloodos/early' /opt/bloodos/rc; sudo touch /crash-1 /still; sync; echo done.", "done.")
        m.type("login on\n")
        time.sleep(1.5)
        start = len(m.text())
        m.type("reboot\n")
        start = m.wait("BOOT: locked until the sign-in", 90, start)
        # The first start stands still and the second one crashes, in this or the other order; the third one is good.
        start = m.wait("Kernel panic", 300, start)
        start = m.wait("VM: linux state 2", 300, start)
        browser(m, "node-red")
        sign_in(m, password)
        start = m.wait("VM: signed in", 60, start)
        time.sleep(2)
        guest(m, "sudo touch /crash-1 /crash-2 /crash-3; sync; echo done.", "done.")
        start = len(m.text())
        m.type("linux stop\n")
        start = m.wait("VM: the guest is gone", 60, start)
        time.sleep(1)
        m.type("linux\n")
        for _ in range(3):
            start = m.wait("Kernel panic", 90, start)
        # Three times, and no fourth.
        start = m.wait("exited", 30, start)
        time.sleep(15)
        assert "VM: linux state 1" not in m.text()[start:], "it went on trying"


def test_restart():
    """A crash of the guest's kernel and a restart from inside bring Linux back, with its files."""
    with machine("linux-restart", stick("linux-restart", SYSTEM, 1400)) as m:
        up(m)
        guest(m, "echo still here > note; sync; echo done.", "done.")
        for line in ("echo c | sudo tee /proc/sysrq-trigger", "sudo busybox reboot"):
            start = len(m.text())
            m.type(f"linux {line}\n")
            start = m.wait("VM: the guest is gone", 40, start)
            m.wait("VM: linux state 2", 60, start)
            time.sleep(1)
            m.key("ctrl", "alt", "b")
            out = guest(m, "cat note; echo done.", "done.")
            assert "still here" in out, out


def test_rust():
    with machine("linux-rust", stick("linux-rust", SYSTEM | {"RUST.SQF": GUEST / "RUST.SQF"}, 1600)) as m:
        up(m)
        out = guest(m, "echo 'fn main() { println!(\"rust {}\", 6 * 7) }' > a.rs; rustc a.rs; ./a; cargo --version", "cargo 1.", 120)
        assert "rust 42" in out, out


def made_image(name: str) -> tuple[Path, tuple]:
    """The image as run.py makes it, and a second drive."""
    config = ProjectConfig(root_dir=ROOT)
    path, other = OUT / "vm" / f"{name}.img", OUT / "vm" / f"{name}-other.img"
    files = release_files(config, select("linux"))
    with room_for([len(data) for _, data in files]):
        build_disk_image(path, config, base=files)
    other.unlink(missing_ok=True)
    run("mkfs.vfat", "-C", "-F", "32", other, 64 * 1024)
    return path, ("-drive", f"if=none,id=o,format=raw,file={other}", "-device", "ide-hd,drive=o,bus=ahci.1")


def test_image():
    """The image as run.py makes it, started while the shell is on another drive."""
    path, more = made_image("linux-image")
    with machine("linux-image", path, more=more) as m:
        ready(m)
        m.type("B:\n")
        time.sleep(1)
        m.type("linux\n")
        m.wait("VM: linux state 2", 120)
        out = guest(m, "cat /usr/share/doc/bash/copyright | head -3; cat /etc/hostname; echo done.", "done.")
        assert "bloodos-linux" in out and "copyright-format" in out, out
        m.shot("screen")


def test_often():
    """Many starts, best with several of these at once on a busy computer: what goes wrong once in thirty shows here."""
    name = f"linux-often{os.environ.get('LANE', '')}"
    bad = 0
    for i in range(ROUNDS):
        path, more = made_image(name)
        with machine(name, path, more=more) as m:
            ready(m)
            m.type("B:\n")
            time.sleep(1)
            m.type("linux\n")
            end = time.monotonic() + 60
            while "VM: linux state 2" not in m.text() and time.monotonic() < end:
                time.sleep(0.5)
            time.sleep(8)
            text = m.text()
            wrong = re.search(r"(BUG:|Oops|WARNING:|panic|segfault|general protection|traps:|stall|refused|DIAG).*", text)
            if wrong:
                # The machine's whole memory, for a look at what was overwritten.
                m.call("pmemsave", val=0, size=2 << 30, filename=str((OUT / "vm" / f"{name}-{i}.ram").resolve()))
        good = "VM: linux state 2" in text and not wrong
        print(f"{name} {i}", "good" if good else f"BAD {wrong and wrong[0]}", flush=True)
        if not good:
            bad += 1
            (OUT / "vm" / f"{name}-{i}.log").write_text(text)
    assert bad == 0, f"{bad} bad starts"


def test_login():
    """With `login on` nothing opens after a restart before somebody signs in, and what was written is still there."""
    with machine("linux-login", stick("linux-login", SYSTEM, 1400)) as m:
        up(m)
        password = new_password(m)
        guest(m, "echo kept over the restart > note; echo done.", "done.")
        m.type("login on\n")
        time.sleep(1.5)
        m.shot("on")
        start = len(m.text())
        m.type("reboot\n")
        start = m.wait("VM: the guest is gone", 40, start)
        start = m.wait("BOOT: locked until the sign-in", 60, start)
        m.wait("VM: linux state 2", 120, start)
        browser(m, "locked")
        m.key("ctrl", "alt", "b")
        m.type("echo open\n")
        time.sleep(3)
        m.shot("still")
        assert "USER: read line" not in m.text()[start:], "the shell took a command before the sign-in"
        # What was typed is in the name field, and Enter went on to the password.
        m.key("shift", "tab")
        m.key("ctrl", "a")
        m.type("admin\t")
        m.key("ctrl", "a")
        m.type(password + "\n")
        m.wait("VM: signed in", 40, start)
        time.sleep(1)
        m.shot("open")
        assert "kept over the restart" in guest(m, "cat note; echo done.", "done.")
        m.type("login off\n")
        time.sleep(1.5)
        start = len(m.text())
        m.type("linux stop\n")
        m.wait("VM: the guest is gone", 40, start)
        start = len(m.text())
        m.type("reboot\n")
        m.wait("USER: prompt", 90, start)
        assert "locked until" not in m.text()[start:]


def test_no_vtx():
    """A CPU without VT-x: a clear answer, and a chosen sign-in does not lock anybody out."""
    path = stick("linux-novtx", {"VMLINUZ": GUEST / "VMLINUZ"})
    run("mcopy", "-i", path, GUEST / "kernel.config.full", "::/LOGIN.ON")
    with machine("linux-novtx", path, cpu="host,-vmx") as m:
        ready(m)
        m.type("linux\n")
        m.wait("exited 0x1", 20)
        time.sleep(1)
        m.shot("screen")


def test_amd():
    """An AMD processor, which QEMU plays without /dev/kvm, its AMD-V included: every instruction of both systems is worked
    out one by one, so this is slow, and says nothing about timing."""
    with machine("linux-amd", stick("linux-amd", SYSTEM, 1400), cpu="EPYC-Rome,svm=on,npt=on") as m:
        m.wait("USER: prompt", 120)
        time.sleep(3)
        m.type("hwtest\n")
        time.sleep(4)
        m.shot("hwtest")
        m.type("linux start\n")
        m.wait("VM: AMD-V on", 60)
        m.wait("VM: linux state 2", 900)
        # The kernel's clock has 10 ms between ticks, AMD-V no timer of its own: a guest must still wake up on time.
        took = naps(m)
        m.shot("started")
        # About 800, and 1500 when only the tick ends a turn.
        assert took < 1200, f"100 naps of 1 ms took {took} ms"


ALL = ("image", "start", "chromium", "rust", "restart", "early", "login", "no_vtx", "home", "home_broken",
       "turned_flip", "turned_right")


def main() -> int:
    chosen = [name for name in sys.argv[2:] if not name.isdigit()]
    if KVM == (chosen == ["amd"]):
        print("linux_test needs /dev/kvm; only `amd`, alone, needs NO_KVM=1")
        return 1
    failed = 0
    for name, test in [(n[5:], f) for n, f in globals().items() if n.startswith("test_")]:
        # The network ones need their other half: linux/check/run.
        if name not in (chosen or ALL):
            continue
        try:
            test()
            print(f"ok {name}")
        except Exception as error:
            failed += 1
            print(f"FAILED {name}: {str(error)[:400]}")
    return failed


sys.exit(main())
