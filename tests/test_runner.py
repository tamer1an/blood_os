from pathlib import Path

from scripts.config import ProjectConfig
from scripts.runner import prepare_esp_disk


def test_config_paths(tmp_path: Path) -> None:
    config = ProjectConfig(root_dir=tmp_path)
    assert config.efi_binary() == tmp_path / "target" / "blood" / "BOOTX64.EFI"
    assert config.chat_program == tmp_path / "target" / "blood" / "user" / "chat.elf"
    assert config.boot_efi_file == tmp_path / "target" / "esp" / "EFI" / "BOOT" / "BOOTX64.EFI"


def test_prepare_esp_disk(tmp_path: Path) -> None:
    config = ProjectConfig(root_dir=tmp_path)
    config.target_dir.mkdir(parents=True)
    config.efi_binary().write_bytes(b"TEST_EFI_DATA")
    assert prepare_esp_disk(config) is True
    assert config.boot_efi_file.read_bytes() == b"TEST_EFI_DATA"


def test_prepare_esp_disk_missing_binary(tmp_path: Path) -> None:
    assert prepare_esp_disk(ProjectConfig(root_dir=tmp_path)) is False
