"""Images made of modules: what is on them, how large they get, and that other systems accept them."""
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

from scripts import mkfat_image
from scripts.config import ProjectConfig
from scripts.fat_check import check_image
from scripts.mkfat_image import PARTITION_START_LBA, SECTOR, build_disk_image, build_fs_bytes, release_files, room_for
from scripts.modules import IMAGES, MODULES, NAMES, Selection, UnknownModule, module_files, select
from scripts.packager import _deploy_files, package_all

ROOT = Path(__file__).resolve().parents[1]
ALWAYS = {"EFI/BOOT/BOOTX64.EFI", "README.TXT", "SYSTEM.CFG", "LICENSES/LICENSE.TXT", "LICENSES/NOTICE.TXT"}


@pytest.fixture
def config(tmp_path: Path) -> ProjectConfig:
    made = ProjectConfig(root_dir=tmp_path)
    (made.target_dir / "user").mkdir(parents=True)
    made.efi_binary().write_bytes(b"MZ" + b"\x01" * 4_000_000)
    for module in MODULES:
        for _, built in module.programs:
            (made.target_dir / "user" / built).write_bytes(built.encode())
        for name in module.guest:
            made.guest_dir.mkdir(exist_ok=True)
            (made.guest_dir / name).write_bytes(name.encode())
    (tmp_path / "linux").mkdir()
    shutil.copy(ROOT / "linux" / "LICENSES.txt", tmp_path / "linux")
    shutil.copytree(ROOT / "modules", tmp_path / "modules")
    for name in ("LICENSE", "NOTICE"):
        shutil.copy(ROOT / name, tmp_path)
    return made


def fsck(image: bytes, path: Path) -> None:
    assert check_image(image) == []
    if shutil.which("fsck.vfat"):
        path.write_bytes(image)
        done = subprocess.run(["fsck.vfat", "-n", str(path)], capture_output=True, text=True, check=False)
        lines = [line.strip() for line in (done.stdout + done.stderr).splitlines() if line.strip()]
        # The label is only in the boot sector, and the count of free clusters is left open: both are allowed.
        allowed = re.compile(r"fsck\.fat |\S+: \d+ files, |Label in boot sector is |\s*Auto-removing label|Free cluster summary uninitialized|Leaving filesystem unchanged")
        assert [line for line in lines if not allowed.match(line)] == [], lines


def test_core_is_the_image_there_was_before_modules(config: ProjectConfig) -> None:
    names = [name for name, _ in release_files(config, Selection())]
    programs = {f"APPS/{name}.MXE" for name in ("SMOKE", "FAULT", "HELLO", "SESSION", "INIT", "SHELL", "CHAT")}
    samples = {"BINARY.BIN", "Протокол запуску ядра.txt", "My Long File Name.txt"}
    assert set(names) == ALWAYS | programs | samples
    assert len(names) == len(set(names))


def test_mini_is_the_system_alone(config: ProjectConfig) -> None:
    files = dict(release_files(config, select("mini")))
    assert files.keys() == ALWAYS
    assert files["SYSTEM.CFG"].endswith(b"MODULES=\n")


def test_choosing_modules() -> None:
    assert select("core", "view,lua", "demos").names == ("chat", "samples", "lua", "view")
    assert select("full", drop="chat").label == "custom"
    assert select("mini", "chat,demos,samples").label == "core"
    assert [select(image).suffix for image in IMAGES] == ["_mini", "", "_full", "_linux", "_home"]
    assert select("core", extra=["model.gguf"]).suffix == "_custom"
    assert not select("core").built_apart and select("mini", "lua").built_apart
    with pytest.raises(UnknownModule, match="luna"):
        select("core", "luna")
    with pytest.raises(UnknownModule, match="lua"):
        select("core", "lua", "lua")


def test_linux_is_chosen_by_name(config: ProjectConfig) -> None:
    assert not any(select(image).has_guest for image in ("mini", "core", "full"))
    names = [name for name, _ in release_files(config, select("linux", "chromium,rust"))]
    guest = {f"LINUX/{name}" for name in ("VMLINUZ", "BASE.SQF", "DATA.IMG", "LADYBIRD.SQF", "CHROMIUM.SQF", "RUST.SQF")}
    assert {name for name in names if "LINUX" in name} == guest | {"LICENSES/LINUX.TXT"}
    home = {name for name, _ in release_files(config, select("home")) if name.startswith("LINUX/")}
    assert home == {f"LINUX/{name}" for name in ("VMLINUZ", "BASE.SQF", "DATA.IMG", "LADYBIRD.SQF", "CHROMIUM.SQF", "HOME.SQF")}
    with pytest.raises(UnknownModule, match="home needs the module linux"):
        select("core", "home")
    with pytest.raises(UnknownModule, match="chromium needs the module linux"):
        select("core", "chromium")


def test_a_stick_keeps_what_was_done_in_linux(config: ProjectConfig, tmp_path: Path) -> None:
    stick = tmp_path / "stick"
    (stick / "LINUX").mkdir(parents=True)
    (stick / "LINUX" / "DATA.IMG").write_bytes(b"flows of the user")
    (stick / "LINUX" / "BASE.SQF").write_bytes(b"old")
    assert _deploy_files(stick, release_files(config, select("linux")), set()) is True
    assert (stick / "LINUX" / "DATA.IMG").read_bytes() == b"flows of the user"
    assert (stick / "LINUX" / "BASE.SQF").read_bytes() == b"BASE.SQF"


def test_downloads_of_linux_are_pinned() -> None:
    for name in ("Dockerfile", "kernel.Dockerfile"):
        text = (ROOT / "linux" / name).read_text(encoding="utf-8")
        stages = set(re.findall(r" AS (\S+)", text))
        for image in re.findall(r"(?m)^ARG \w+=(\S+:\S+)$", text) + re.findall(r"(?m)^FROM (\S+)", text):
            assert image in stages | {"scratch"} or image.startswith("${") or re.search(r"@sha256:[0-9a-f]{64}$", image), image
        assert text.count("curl -f") == text.count("sha256sum -c")
    for lock in ("nodered", "home", "check"):
        text = (ROOT / "linux" / lock / "package-lock.json").read_text(encoding="utf-8")
        assert text.count('"resolved"') == text.count('"integrity": "sha512-') > 0


def test_a_module_that_was_not_built_stops_the_image(config: ProjectConfig) -> None:
    (config.target_dir / "user" / "luarun.elf").unlink()
    assert package_all(config, select("mini", "lua")) is False
    assert package_all(config, select("mini")) is True


def made_of(config: ProjectConfig, tmp_path: Path, own: dict[str, int], image: str = "mini") -> bytearray:
    paths = []
    for name, size in own.items():
        paths.append(tmp_path / name)
        with paths[-1].open("wb") as file:
            file.truncate(size)
    files = release_files(config, select(image, extra=paths))
    with room_for([len(data) for _, data in files]):
        return build_fs_bytes(config, base=files)


@pytest.mark.parametrize("first", [40 << 20, 560 << 20])
def test_a_file_behind_a_large_one_is_found(config: ProjectConfig, tmp_path: Path, first: int) -> None:
    fsck(made_of(config, tmp_path, {"A.BIN": first, "B.BIN": 10}), tmp_path / "fs.img")


def test_many_names_that_start_alike(config: ProjectConfig, tmp_path: Path) -> None:
    fsck(made_of(config, tmp_path, {f"mindlm-number-{i}.gguf": 9 for i in range(120)}), tmp_path / "fs.img")


def test_empty_files_and_names_of_13(config: ProjectConfig, tmp_path: Path) -> None:
    made = made_of(config, tmp_path, {"EMPTY.TXT": 0, "123456789.txt": 5, "abcdefghij-123456789012.txt": 5})
    fsck(made, tmp_path / "fs.img")
    # A name that fills its entries has no zero behind it.
    assert mkfat_image.lfn_entry_count("123456789.txt") == 1
    assert len(mkfat_image.lfn_entries("123456789.txt", 0)) == 1


def test_a_name_outside_the_basic_plane(config: ProjectConfig, tmp_path: Path) -> None:
    made = made_of(config, tmp_path, {"drop \N{DROP OF BLOOD}.txt": 9})
    assert "\N{DROP OF BLOOD}".encode("utf-16-le") in made
    fsck(made, tmp_path / "fs.img")


@pytest.mark.parametrize("name", ["efi", "Apps", "licenses", "a:b.gguf", "abc.", "what?", "x" * 256, "con.txt", "LPT1"])
def test_names_that_cannot_be_on_an_image(config: ProjectConfig, tmp_path: Path, name: str) -> None:
    (tmp_path / "own").mkdir()
    own = tmp_path / "own" / name
    if name.lower() in ("efi", "apps", "licenses"):
        own.write_bytes(b"x")
    with pytest.raises(RuntimeError, match="name"):
        release_files(config, select("core", extra=[own]))


def test_the_file_table_fits_at_every_size() -> None:
    before = mkfat_image.TOTAL_SECTORS, mkfat_image.SECTORS_PER_CLUSTER
    try:
        for megabytes in range(34, 4097):
            mkfat_image.TOTAL_SECTORS = megabytes * 2048
            mkfat_image.set_geometry(8 if megabytes >= 512 else 1)
            entries = mkfat_image.fat_sectors_per_fat() * 128
            assert mkfat_image.total_clusters() >= 65525, megabytes
            assert entries - 1024 < mkfat_image.total_clusters() + 2 <= entries, megabytes
    finally:
        mkfat_image.TOTAL_SECTORS = before[0]
        mkfat_image.set_geometry(before[1])


def test_the_folder_keeps_what_is_not_ours(config: ProjectConfig, tmp_path: Path) -> None:
    tree = config.usb_tree_dir("_custom")
    first, second = tmp_path / "A.BIN", tmp_path / "B.BIN"
    first.write_bytes(b"a")
    second.write_bytes(b"b")
    assert package_all(config, select("mini", "lua", extra=[first, second]))
    (tree / "B.BIN").write_bytes(b"changed by the user")
    (tree / "APPS" / "OWN.MXE").write_bytes(b"program of the user")
    (tree / "README.TXT").write_bytes(b"notes of the user")
    assert package_all(config, select("mini", "chat"))
    left = {path.relative_to(tree).as_posix() for path in tree.rglob("*") if path.is_file()}
    assert left == ALWAYS | {"APPS/CHAT.MXE", "README_DIST.txt", "B.BIN", "APPS/OWN.MXE", "README.TXT.yours1"}
    assert (tree / "README.TXT.yours1").read_bytes() == b"notes of the user"


def test_two_files_of_one_name_are_refused(config: ProjectConfig, tmp_path: Path) -> None:
    own = tmp_path / "readme.txt"
    own.write_text("mine")
    with pytest.raises(RuntimeError, match="readme.txt"):
        release_files(config, select("mini", extra=[own]))


@pytest.mark.parametrize("image", IMAGES)
def test_every_image_passes_the_file_system_check(config: ProjectConfig, tmp_path: Path, image: str) -> None:
    files = release_files(config, select(image))
    with room_for([len(data) for _, data in files]):
        made = build_fs_bytes(config, base=files)
    assert len(made) == mkfat_image.MIN_SECTORS * SECTOR
    fsck(made, tmp_path / "fs.img")


@pytest.mark.parametrize("megabytes, cluster", [(60, 512), (600, 4096)])
def test_the_image_grows_with_the_files(config: ProjectConfig, tmp_path: Path, megabytes: int, cluster: int) -> None:
    own = tmp_path / "MODEL.GGUF"
    with own.open("wb") as file:
        file.truncate(megabytes << 20)
        file.seek(-4, 2)
        file.write(b"last")
    files = release_files(config, select("mini", extra=[own]))
    with room_for([len(data) for _, data in files]):
        build_disk_image(tmp_path / "disk.img", config, base=files)
    disk = (tmp_path / "disk.img").read_bytes()
    made = disk[PARTITION_START_LBA * SECTOR:]
    assert struct.unpack_from("<I", disk, 446 + 12)[0] * SECTOR == len(made)
    assert made[13] * SECTOR == cluster
    fat_sectors = struct.unpack_from("<I", made, 36)[0]
    clusters = (len(made) // SECTOR - 32 - 2 * fat_sectors) // made[13]
    assert 65525 <= clusters <= fat_sectors * SECTOR // 4 - 2
    assert megabytes << 20 < len(made) < (megabytes + 64) << 20
    assert b"last" in made
    # The next image is small again.
    assert mkfat_image.TOTAL_SECTORS == mkfat_image.MIN_SECTORS and mkfat_image.SECTORS_PER_CLUSTER == 1
    fsck(made, tmp_path / "fs.img")


def test_too_much_is_refused_before_the_work() -> None:
    with pytest.raises(RuntimeError, match="4 GiB"):
        with room_for([5 << 30]):
            pass


def test_packages_of_modules_are_pinned() -> None:
    lock = (ROOT / "modules" / "package.lock").read_text(encoding="utf-8")
    assert set(re.findall(r'name: "(\w+)"', lock)) == {"ansi", "html", "lua", "md"}
    assert len(re.findall(r'hash: "blake3:[0-9a-f]{64}"', lock)) == 4
    assert set(re.findall(r'url: "([^"]+)"', lock)) == {"https://github.com/anomalyco/blood.git"}


def test_modules_bring_their_licences(config: ProjectConfig) -> None:
    files = dict(release_files(config, select("full")))
    for name, holders in {"LUA": ("Anomaly", "Khaled Ferjani"), "VIEW": ("Anomaly",)}.items():
        text = files[f"LICENSES/{name}.TXT"].decode()
        assert "Permission is hereby granted" in text and "WITHOUT WARRANTY" in text
        assert all(f"Copyright (c) 2026 {holder}" in text for holder in holders)


def test_makefile_and_list_name_the_same_modules() -> None:
    made = re.search(r"(?m)^MODULES := (.+)$", (ROOT / "blood" / "Makefile").read_text(encoding="utf-8")).group(1)
    assert set(made.split()) == {module.source for module in MODULES if module.source}
    assert len(NAMES) == len(set(NAMES))
    for module in MODULES:
        if module.source:
            assert module_files(ProjectConfig(root_dir=ROOT), module)[1:], f"{module.name} has no example"
