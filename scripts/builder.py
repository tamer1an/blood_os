"""Builds Mind OS with the Blood toolchain, which lives in a container (blood/tools/Dockerfile)."""
import os
import shutil
import subprocess

from scripts.config import ProjectConfig
from scripts.logger import log_error, log_step, log_success

IMAGE = "mindos-blood-dev"
SOURCE = "/mind_os"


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


def container_command(config: ProjectConfig, *target: str) -> list[str]:
    """`make <target>` in the container, on this working copy."""
    home = config.root_dir / "target" / "blood-home"
    home.mkdir(parents=True, exist_ok=True)
    command = [str(config.find_docker()), "run", "--rm", "--network", "none", "-v", f"{config.root_dir}:{SOURCE}", "-w", SOURCE]
    if hasattr(os, "getuid"):
        command += ["-u", f"{os.getuid()}:{os.getgid()}"]
    # Git refuses a working copy of another user, which is what a mounted folder can look like.
    git = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": SOURCE}
    for name, value in {"HOME": f"{SOURCE}/target/blood-home", "BLOOD_CPU": "generic", **git}.items():
        command += ["-e", f"{name}={value}"]
    return [*command, IMAGE, "make", "-C", "blood", *target]


def _make(config: ProjectConfig, *target: str) -> bool:
    if not ensure_toolchain(config):
        return False
    code = subprocess.run(container_command(config, *target), check=False).returncode
    if code != 0:
        log_error(f"make {' '.join(target)} failed with exit code {code}.")
    return code == 0


def build_project(config: ProjectConfig) -> bool:
    log_step("Building Mind OS")
    if not _make(config, "all"):
        return False
    binary = config.efi_binary()
    if not binary.is_file():
        log_error(f"Binary {binary} was not found after the build.")
        return False
    log_success(f"Build succeeded: {binary} ({binary.stat().st_size} bytes)")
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
