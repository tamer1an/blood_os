from pathlib import Path

from scripts.config import APPS_DIR, ProjectConfig, USER_PROGRAMS
from scripts.mkfat_image import demo_files
from scripts.packager import _deploy_files


def test_demo_files_include_every_user_program(tmp_path: Path) -> None:
    config = ProjectConfig(root_dir=tmp_path)
    config.user_program.parent.mkdir(parents=True)
    expected = {}
    for name, attribute in USER_PROGRAMS:
        program = getattr(config, attribute)
        program.write_bytes(name.encode("ascii"))
        expected[name] = program.read_bytes()

    files = dict(demo_files(config))

    for name, data in expected.items():
        assert files[f"{APPS_DIR}/{name}"] == data


def test_release_files_skip_test_fixtures(tmp_path: Path) -> None:
    config = ProjectConfig(root_dir=tmp_path)
    config.user_program.parent.mkdir(parents=True)
    for _, attribute in USER_PROGRAMS:
        getattr(config, attribute).write_bytes(b"PROGRAM")

    test_files = dict(demo_files(config))
    release_files = dict(demo_files(config, test_files=False))

    assert "BIGLOG.TXT" in test_files
    assert "FRAGMENTED.BIN" in test_files
    assert "BIGLOG.TXT" not in release_files
    assert "FRAGMENTED.BIN" not in release_files
    assert "BINARY.BIN" in release_files
    assert f"{APPS_DIR}/CHAT.MXE" in release_files


def test_a_stick_gets_the_files(tmp_path: Path) -> None:
    files = [("EFI/BOOT/BOOTX64.EFI", b"NEW"), ("APPS/HELLO.MXE", b"HELLO"), ("README.TXT", b"ours"), ("MODEL.GGUF", b"model")]
    (tmp_path / "EFI" / "BOOT").mkdir(parents=True)
    (tmp_path / "EFI" / "BOOT" / "BOOTX64.EFI").write_bytes(b"OLD")
    (tmp_path / "README.TXT").write_bytes(b"notes of the user")

    assert _deploy_files(tmp_path, files, {"MODEL.GGUF"}) is True
    assert (tmp_path / "EFI" / "BOOT" / "BOOTX64.EFI").read_bytes() == b"NEW"
    assert (tmp_path / "APPS" / "HELLO.MXE").read_bytes() == b"HELLO"
    assert (tmp_path / "README.TXT").read_bytes() == b"notes of the user"


def test_a_folder_in_the_way_stops_the_copy(tmp_path: Path) -> None:
    (tmp_path / "APPS").write_bytes(b"a file with the name of our folder")

    assert _deploy_files(tmp_path, [("README.TXT", b"ours"), ("APPS/HELLO.MXE", b"HELLO")], set()) is False
    assert not (tmp_path / "README.TXT").exists()


def test_a_file_in_the_way_stops_the_copy(tmp_path: Path) -> None:
    (tmp_path / "MODEL.GGUF").write_bytes(b"another model")
    files = [("EFI/BOOT/BOOTX64.EFI", b"NEW"), ("MODEL.GGUF", b"model")]

    assert _deploy_files(tmp_path, files, {"MODEL.GGUF"}) is False
    assert (tmp_path / "MODEL.GGUF").read_bytes() == b"another model"
    assert not (tmp_path / "EFI").exists()
