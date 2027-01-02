"""Builds Blood OS with the Blood toolchain, which lives in a container (blood/tools/Dockerfile)."""
import os
import shutil
import subprocess

from scripts.config import ProjectConfig
from scripts.logger import log_error, log_step, log_success

IMAGE = "blood-os-dev"
SOURCE = "/blood_os"


def ensure_toolchain(config: ProjectConfig) -> bool:
    docker = config.find_docker()
    if not docker:
        log_error("Docker is not installed. The Blood toolchain runs in a container.")
        return False
    if subprocess.run([str(docker), "image", "inspect", IMAGE], capture_output=True, check=False).returncode == 0:
        return True
    log_step("Building the toolchain container (once, needs the network)")
    built = subprocess.run([str(docker), "build", "-t", IMAGE, str(config.root_dir / "blood" / "tools")], check=False)
    if built.returncode != 0:
        log_error("The toolchain container could not be built. Is Docker running?")
    return built.returncode == 0


def container_command(config: ProjectConfig, *target: str, network: bool = False) -> list[str]:
    """`make <target>` in the container, on this working copy. Without a network unless a step is there to download."""
    home = config.root_dir / "target" / "blood-home"
    home.mkdir(parents=True, exist_ok=True)
    command = [str(config.find_docker()), "run", "--rm", *([] if network else ["--network", "none"]), "-v", f"{config.root_dir}:{SOURCE}", "-w", SOURCE]
    if hasattr(os, "getuid"):
        command += ["-u", f"{os.getuid()}:{os.getgid()}"]
    # Git refuses a working copy of another user, which is what a mounted folder can look like.
    git = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": SOURCE}
    for name, value in {"HOME": f"{SOURCE}/target/blood-home", "BLOOD_CPU": "generic", **git}.items():
        command += ["-e", f"{name}={value}"]
    return [*command, IMAGE, "make", "-C", "blood", *target]


def _make(config: ProjectConfig, *target: str, network: bool = False) -> bool:
    if not ensure_toolchain(config):
        return False
    code = subprocess.run(container_command(config, *target, network=network), check=False).returncode
    if code != 0:
        log_error(f"make {' '.join(target)} failed with exit code {code}.")
    return code == 0


def build_project(config: ProjectConfig) -> bool:
    log_step("Building Blood OS")
    if not _make(config, "all"):
        return False
    binary = config.efi_binary()
    if not binary.is_file():
        log_error(f"Binary {binary} was not found after the build.")
        return False
    log_success(f"Build succeeded: {binary} ({binary.stat().st_size} bytes)")
    return True


def build_modules(config: ProjectConfig) -> bool:
    """The optional programs of modules/. Their packages are downloaded once for each package.lock."""
    lock = (config.root_dir / "modules" / "package.lock").read_bytes()
    fetched = config.root_dir / "target" / "blood-home" / "modules.lock"
    if fetched.is_file() and fetched.read_bytes() == lock:
        log_step("Building the modules")
        if _make(config, "modules"):
            return True
        # Perhaps the packages have been deleted from the cache since.
    log_step("Downloading the packages of the modules (needs the network)")
    if not _make(config, "modules-fetch", network=True):
        return False
    log_step("Building the modules")
    return _make(config, "modules")


def build_guest(config: ProjectConfig) -> bool:
    """Linux for the module `linux`: its kernel, and its files as images. Docker keeps every step that did not change."""
    docker = config.find_docker()
    if not docker:
        log_error("Docker is not installed. Linux is put together in containers.")
        return False
    source = config.root_dir / "linux"
    for recipe, what in (("kernel.Dockerfile", "kernel"), ("Dockerfile", "files")):
        log_step(f"Building Linux for the virtual machine: {what} (the first time takes minutes and needs the network)")
        command = [str(docker), "build", "-f", str(source / recipe), "--output", str(config.guest_dir), str(source)]
        if subprocess.run(command, check=False).returncode != 0:
            log_error(f"The {what} of Linux could not be built.")
            return False
    return True


def check_project(config: ProjectConfig) -> bool:
    log_step("Checking the code and running the unit tests")
    return _make(config, "test")


def clean_project(config: ProjectConfig) -> bool:
    log_step(f"Deleting {config.target_dir}")
    if config.target_dir.is_dir():
        shutil.rmtree(config.target_dir)
    log_success("Build directory deleted.")
    return True
