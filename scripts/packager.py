import ctypes
import hashlib
import json
import shutil
import string
import sys
import zipfile
from itertools import count
from pathlib import Path

from scripts.config import APPS_DIR, ProjectConfig
from scripts.logger import log_error, log_step, log_success, log_warning
from scripts.mkfat_image import build_disk_image, release_files, room_for
from scripts.modules import GUEST_DATA, GUEST_DIR, Selection

DRIVE_REMOVABLE = 2

DIST_README = """Blood OS USB distribution
========================

How to boot
-----------
1. Format a USB stick as FAT32 (UEFI reads only FAT).
2. Copy the ENTIRE contents of this folder onto the stick, keeping the
   EFI folder layout exactly as is.
3. Reboot, open the firmware boot menu (usually F12/F11/F8/Esc) and pick
   the USB drive entry marked "UEFI:".

Do not rename BOOTX64.EFI and do not move it out of EFI/BOOT — this exact
path is what UEFI firmware looks up automatically.

Requirements
------------
- A 64-bit x86 PC or Intel Mac with UEFI (CSM/Legacy off, Secure Boot off).
- Any FAT32 USB stick. The OS itself is one file of about 4 MB.
- A PS/2 or USB keyboard; a mouse is optional.
- No internal disk is required: the system runs from the stick.

Files of the core image
-----------------------
EFI/BOOT/BOOTX64.EFI      The OS itself (UEFI fallback boot path).
README.TXT                Short greeting, try: cat README.TXT
SYSTEM.CFG                Sample config readable from the OS shell.
BINARY.BIN                Binary blob to test binary detection: cat BINARY.BIN
My Long File Name.txt     Long name with spaces: LFN + case-insensitive lookup.
Протокол запуску ядра.txt Cyrillic long name: LFN + font rendering, try:
                          cat протокол запуску ядра.txt
APPS/HELLO.MXE            Ring 3 demo program: run hello
APPS/SESSION.MXE          Interactive Ring 3 demo: run session
APPS/INIT.MXE             Ring 3 init with the user shell: run init
APPS/SHELL.MXE            Ring 3 user shell: run shell
APPS/CHAT.MXE             Local AI chat on MindLM: chat qwen

Notes
-----
- Blood OS reads GPT partitions, FAT16/32 and exFAT (read/write), and NTFS (read-only);
  it drives ATA/PIO, AHCI, NVMe and USB mass-storage devices. `drives` numbers every
  partition with its type and filesystem; `drive B 4` mounts the one you choose.
  BitLocker volumes are detected and reported as locked, not unlocked.
- The boot stick itself must be FAT32, because UEFI firmware reads only FAT.
  Sticks larger than 32 GB are formatted as exFAT by Windows; reformat the
  boot stick as FAT32. exFAT and NTFS are supported as data volumes.
- Developer shortcut: `python run.py --usb` rebuilds the OS and copies
  BOOTX64.EFI plus the demo programs onto a plugged-in FAT32 stick
  (auto-detected).

Українська версія
=================

Як завантажити
--------------
1. Відформатуйте флешку у FAT32 (UEFI читає лише FAT).
2. Скопіюйте ВЕСЬ вміст цієї теки на флешку, зберігаючи структуру теки EFI.
3. Перезавантажте ПК, відкрийте меню завантаження прошивки (зазвичай
   F12/F11/F8/Esc) і оберіть запис "UEFI:" із назвою флешки.

Не перейменовуйте BOOTX64.EFI і не виносьте його з теки EFI/BOOT — саме
цей шлях прошивка UEFI шукає автоматично.

Вимоги
------
- 64-бітний x86 ПК або Intel Mac з UEFI (CSM/Legacy вимкнено, Secure Boot вимкнено).
- Будь-яка FAT32-флешка. Сама ОС — один файл розміром близько 4 МБ.
- Клавіатура PS/2 або USB; мишка необов'язкова.
- Внутрішній диск не потрібен: система працює з флешки.

Файли образу core
-----------------
EFI/BOOT/BOOTX64.EFI      Сама ОС (fallback-шлях завантаження UEFI).
README.TXT                Коротке привітання, спробуйте: cat README.TXT
SYSTEM.CFG                Приклад конфігураційного файла для шелла ОС.
BINARY.BIN                Бінарний файл для перевірки детекту бінарного:
                          cat BINARY.BIN
My Long File Name.txt     Довге ім'я з пробілами: LFN і пошук без урахування
                          регістру.
Протокол запуску ядра.txt Кириличне довге ім'я: LFN і рендеринг шрифту,
                          спробуйте: cat протокол запуску ядра.txt
APPS/HELLO.MXE            Демонстраційна програма Ring 3: run hello
APPS/SESSION.MXE          Інтерактивна програма Ring 3: run session
APPS/INIT.MXE             Ring 3 init із користувацькою оболонкою: run init
APPS/SHELL.MXE            Користувацька оболонка Ring 3: run shell
APPS/CHAT.MXE             Локальний AI-чат на MindLM: chat qwen

Примітки
--------
- Blood OS читає GPT-розділи, FAT16/32 та exFAT (читання й запис) і NTFS (лише
  читання); бачить диски ATA/PIO, AHCI, NVMe і USB-накопичувачі. `drives` нумерує
  кожен розділ із типом і файловою системою; `drive B 4` монтує вибраний.
  Томи BitLocker розпізнаються й показуються як заблоковані, без розблокування.
- Завантажувальна флешка має бути FAT32, бо прошивка UEFI читає лише FAT.
  Флешки більші за 32 ГБ Windows форматує як exFAT; переформатуйте
  завантажувальну у FAT32. exFAT і NTFS підтримуються як розділи даних.
- Розробникам: `python run.py --usb` перезбирає ОС і копіює BOOTX64.EFI
  та демонстраційні програми на вставлену FAT32-флешку (визначається
  автоматично).
"""


def _readme(selection: Selection) -> str:
    """The sheet for the stick, which names what this image holds."""
    lines = [f"{module.name:<26}{module.about}" for module in selection.modules]
    listed = "\n".join(["Modules of this image / Модулі цього образу", "-" * 43, *(lines or ["none / немає"])])
    return f"{DIST_README}\n{listed}\n"


def _write_tree(config: ProjectConfig, selection: Selection, files: list[tuple[str, bytes]]) -> None:
    """The folder with the files of the image. What an earlier run put there and nobody changed goes; the rest stays."""
    tree = config.usb_tree_dir(selection.suffix)
    record = config.dist_dir / f".files{selection.suffix}.json"
    try:
        before = json.loads(record.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        before = {}
    now = {name: hashlib.sha256(data).hexdigest().upper() for name, data in files}
    current = {name.upper() for name in now}
    for name, digest in before.items():
        old = tree.joinpath(*name.split("/"))
        if name.upper() not in current and old.is_file():
            if _sha256(old) == digest:
                old.unlink()
            else:
                log_warning(f"{old} was changed since it was made; it stays in the folder but is not in the image.")
    made = {name.upper(): digest for name, digest in before.items()}
    for name, data in files:
        target = tree.joinpath(*name.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        # A folder from before there was a record holds only files of earlier builds.
        if made and target.is_file() and _sha256(target) not in (now[name], made.get(name.upper())):
            kept = next(path for n in count(1) if not (path := target.with_name(f"{target.name}.yours{n}")).exists())
            target.rename(kept)
            log_warning(f"{target} was yours or changed by you; it is now {kept.name}.")
        target.write_bytes(data)
    record.write_text(json.dumps(now, indent=1, ensure_ascii=False), encoding="utf-8")


def _write_zip(path: Path, files: list[tuple[str, bytes]]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files):
            archive.writestr(f"bloodos_usb/{name}", data)


def package_all(config: ProjectConfig, selection: Selection = Selection()) -> bool:
    """The folder, the disk image, the archive and their checksums, for one selection of modules."""
    src_efi = config.efi_binary()
    if not src_efi.is_file():
        log_error(f"File {src_efi} was not found. Build the project first.")
        return False
    log_step(f"Packaging the {selection.label} image: {' '.join(selection.names) or 'no modules'}")
    try:
        dist, suffix = config.dist_dir, selection.suffix
        dist.mkdir(parents=True, exist_ok=True)
        files = release_files(config, selection)
        shown = [*files, ("README_DIST.txt", _readme(selection).encode("utf-8"))]
        image = config.usb_disk_image(suffix)
        with room_for([len(data) for _, data in files]):
            build_disk_image(image, config, base=files)
        _write_tree(config, selection, shown)
        archive = dist / f"bloodos_usb{suffix}.zip"
        _write_zip(archive, shown)
        made = [image, archive]
        if not suffix:
            made.append(dist / "BOOTX64.EFI")
            shutil.copyfile(src_efi, made[-1])
            for name in ("LICENSE", "NOTICE"):
                shutil.copyfile(config.root_dir / name, dist / f"{name}.txt")
        sums = "\n".join(f"{_sha256(path)}  {path.name}" for path in made)
        (dist / f"SHA256SUMS{suffix}.txt").write_text(sums + "\n", encoding="utf-8")
        content = sum(len(data) for _, data in files)
        log_success(f"{image.name}: {content / 1e6:.1f} MB of files in an image of {image.stat().st_size / 1e6:.1f} MB")
        return True
    except (OSError, RuntimeError, MemoryError) as exc:
        log_error(f"Failed to package the image: {exc or 'not enough memory'}")
        return False


def _volume_info(letter: str) -> tuple[bool, str, str]:
    root = f"{letter}:\\"
    fs = ctypes.create_unicode_buffer(64)
    label = ctypes.create_unicode_buffer(261)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(root, label, 261, None, None, None, fs, 64)
    return bool(ok), fs.value, label.value


def _is_deployable(letter: str) -> tuple[bool, str]:
    kind = ctypes.windll.kernel32.GetDriveTypeW(f"{letter}:\\")
    if kind != DRIVE_REMOVABLE:
        return False, f"{letter}: not a removable drive (type {kind})"
    _, fs, _ = _volume_info(letter)
    if fs.upper() != "FAT32":
        return False, f"{letter}: filesystem {fs or '?'} — UEFI boots only from FAT32"
    return True, ""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _deploy_files(root: Path, files: list[tuple[str, bytes]], wanted: set[str]) -> bool:
    """Copies files to a stick and reads them back. Files of the user's own that are in the way are not replaced."""
    def differs(target: Path, data: bytes) -> bool:
        return target.exists() and (not target.is_file() or target.stat().st_size != len(data) or target.read_bytes() != data)

    places = [(name, root.joinpath(*name.split("/")), data) for name, data in files]
    for name, target, data in places:
        if name in wanted and differs(target, data):
            log_error(f"{target} is already there and different. Rename or delete it first; nothing was copied.")
            return False
        if target.is_dir() or any(parent.is_file() for parent in target.parents):
            log_error(f"{target} cannot be written: a file and a folder have the same name. Nothing was copied.")
            return False
    missing = sum(len(data) + 65536 for _, target, data in places if not target.exists())
    if missing > shutil.disk_usage(root).free:
        log_error(f"The stick has no room for {missing // 1000000 + 1} MB. Nothing was copied.")
        return False
    for name, target, data in places:
        ours = name.startswith(("EFI/BOOT/", f"{APPS_DIR}/", "LICENSES/", f"{GUEST_DIR}/")) and name != f"{GUEST_DIR}/{GUEST_DATA}"
        if not ours and differs(target, data):
            log_warning(f"{target} is already there and different; it stays as it is.")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if target.read_bytes() != data:
            log_error(f"{target}: what was written cannot be read back.")
            return False
        log_success(f"{name} ({len(data)} bytes)")
    return True


def deploy_usb(config: ProjectConfig, letter: str | None = None, selection: Selection = Selection()) -> bool:
    if sys.platform != "win32":
        log_error("--usb finds sticks only on Windows. Here, use --dist and write the image to the stick.")
        return False
    src_efi = config.efi_binary()
    if not src_efi.is_file():
        log_error(f"File {src_efi} was not found. Build the project first (--build).")
        return False
    log_step(f"source {src_efi.name}: sha256 {_sha256(src_efi)}")

    if letter:
        target = letter.strip().rstrip(":\\/").upper()
        if len(target) != 1 or target not in string.ascii_uppercase:
            log_error(f"Invalid drive letter: {letter!r}")
            return False
        ok, reason = _is_deployable(target)
        if not ok:
            log_error(reason)
            return False
    else:
        candidates = [l for l in string.ascii_uppercase if _is_deployable(l)[0]]
        if len(candidates) == 1:
            target = candidates[0]
            log_step(f"USB stick detected automatically: {target}:")
        elif len(candidates) == 0:
            log_error(
                "FAT32 USB stick was not found. Format it as FAT32 (or write "
                "dist/bloodos_usb.img with Rufus/Etcher) and insert it."
            )
            return False
        else:
            listing = ", ".join(f"{l}:" for l in candidates)
            log_error(f"Found multiple FAT32 sticks ({listing}) — specify a drive letter: run.py --usb <letter>")
            return False

    try:
        files = release_files(config, selection)
        _, _, label = _volume_info(target)
        log_step(f"Copying the {selection.label} image to {target}: ({label or 'no label'})")
        return _deploy_files(Path(f"{target}:\\"), files, {path.name for path in selection.extra})
    except (OSError, RuntimeError, MemoryError) as exc:
        log_error(f"Failed to copy to {target}: {exc or 'not enough memory'}")
        return False
