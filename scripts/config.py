import os
import shutil
from dataclasses import dataclass
from pathlib import Path

USER_PROGRAMS = (
    ("SMOKE.MXE", "user_program"),
    ("FAULT.MXE", "fault_program"),
    ("HELLO.MXE", "hello_program"),
    ("SESSION.MXE", "session_program"),
    ("INIT.MXE", "init_program"),
    ("SHELL.MXE", "shell_program"),
    ("CHAT.MXE", "chat_program"),
)

APPS_DIR = "APPS"


@dataclass(frozen=True)
class ProjectConfig:
    root_dir: Path
    esp_dir_name: str = "esp"

    @property
    def target_dir(self) -> Path:
        return self.root_dir / "target" / "blood"

    @property
    def guest_dir(self) -> Path:
        return self.root_dir / "target" / "linux"

    @property
    def esp_dir(self) -> Path:
        return self.root_dir / "target" / self.esp_dir_name

    @property
    def fat_disk_image(self) -> Path:
        return self.root_dir / "target" / "bloodos_fat32.img"

    @property
    def user_program(self) -> Path:
        return self.target_dir / "user" / "smoke.elf"

    @property
    def fault_program(self) -> Path:
        return self.target_dir / "user" / "fault.elf"

    @property
    def hello_program(self) -> Path:
        return self.target_dir / "user" / "hello.elf"

    @property
    def session_program(self) -> Path:
        return self.target_dir / "user" / "session.elf"

    @property
    def init_program(self) -> Path:
        return self.target_dir / "user" / "init.elf"

    @property
    def shell_program(self) -> Path:
        return self.target_dir / "user" / "shell.elf"

    @property
    def chat_program(self) -> Path:
        return self.target_dir / "user" / "chat.elf"

    @property
    def ahci_disk_image(self) -> Path:
        return self.root_dir / "target" / "bloodos_ahci.img"

    @property
    def nvme_disk_image(self) -> Path:
        return self.root_dir / "target" / "bloodos_nvme.img"

    @property
    def dist_dir(self) -> Path:
        return self.root_dir / "dist"

    def usb_tree_dir(self, suffix: str = "") -> Path:
        return self.dist_dir / f"USB_drive{suffix}"

    def usb_disk_image(self, suffix: str = "") -> Path:
        return self.dist_dir / f"bloodos_usb{suffix}.img"

    @property
    def boot_dir(self) -> Path:
        return self.esp_dir / "EFI" / "BOOT"

    @property
    def boot_efi_file(self) -> Path:
        return self.boot_dir / "BOOTX64.EFI"

    def efi_binary(self) -> Path:
        return self.target_dir / "BOOTX64.EFI"

    def find_docker(self) -> Path | None:
        return self._find_tool("docker", [Path("C:/Program Files/Docker/Docker/resources/bin/docker.exe")])

    def find_qemu(self) -> Path | None:
        env_val = os.environ.get("QEMU_PATH")
        if env_val and Path(env_val).is_file():
            return Path(env_val)
        candidates = [
            Path("C:/dev/software/qemu/qemu-system-x86_64.exe"),
            Path("C:/dev/qemu/qemu-system-x86_64.exe"),
            Path("C:/Program Files/qemu/qemu-system-x86_64.exe"),
            Path("C:/Program Files (x86)/qemu/qemu-system-x86_64.exe"),
        ]
        return self._find_tool("qemu-system-x86_64", candidates)

    def find_ovmf(self) -> Path | None:
        env_val = os.environ.get("OVMF_PATH")
        if env_val and Path(env_val).is_file():
            return Path(env_val)
        qemu = self.find_qemu()
        candidates = []
        if qemu:
            candidates.extend([
                qemu.parent / "OVMF.fd",
                qemu.parent / "share" / "OVMF.fd",
            ])
        candidates.extend([
            Path("C:/dev/software/qemu/OVMF.fd"),
            Path("C:/dev/qemu/OVMF.fd"),
            Path("C:/Program Files/qemu/share/OVMF.fd"),
            Path("/usr/share/ovmf/OVMF.fd"),
        ])
        for cand in candidates:
            if cand.is_file():
                return cand
        return None

    def _find_tool(self, name: str, fallback_paths: list[Path]) -> Path | None:
        found = shutil.which(name)
        if found:
            return Path(found)
        for path in fallback_paths:
            if path.is_file():
                return path
        return None


def get_default_config() -> ProjectConfig:
    return ProjectConfig(root_dir=Path(__file__).resolve().parent.parent)
