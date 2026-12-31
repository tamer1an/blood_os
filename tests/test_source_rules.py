"""Rules about the source that no unit test and no compiler can see."""
import re
from pathlib import Path

BLOOD = Path(__file__).resolve().parents[1] / "blood"
ABI = re.compile(r"(?m)^(?:pub |priv )?const ((?:SYS|INFO|CAP|O)_[A-Z_]+): u64 = (0x[0-9a-fA-F]+|\d+)$")


def constants(path: str) -> dict[str, int]:
    return {name: int(value, 0) for name, value in ABI.findall((BLOOD / path).read_text(encoding="utf-8"))}


def test_programs_and_kernel_agree_on_the_numbers() -> None:
    kernel = constants("os/user/abi.blood") | constants("os/user/cap.blood")
    user = constants("user/sys.blood")
    known = kernel.keys() & user.keys()
    assert {"SYS_READ", "SYS_PAGER", "INFO_CPU", "CAP_SYS_BOOT"} <= known
    assert {name: kernel[name] for name in known} == {name: user[name] for name in known}
    assert not {name for name in user.keys() - known if name.startswith("SYS_")}


def test_the_kernel_never_switches_smap_off() -> None:
    sources = [*BLOOD.glob("rt/*.[cSh]"), *BLOOD.glob("hw/*.blood"), *BLOOD.glob("os/**/*.blood")]
    assert len(sources) > 100
    for path in sources:
        assert not re.search(r"\b(?:stac|clac)\b", path.read_text(encoding="utf-8")), path


def test_program_versions_are_semantic() -> None:
    text = (BLOOD / "user" / "versions.blood").read_text(encoding="utf-8")
    versions = dict(re.findall(r'pub const (\w+): str = "([^"]+)"', text))
    assert {"CHAT", "SHELL", "INIT", "HELLO", "SESSION"} <= versions.keys()
    assert all(re.fullmatch(r"\d+\.\d+\.\d+", version) for version in versions.values())


def test_every_part_has_the_same_version() -> None:
    packages = [path.read_text(encoding="utf-8") for path in BLOOD.glob("*/package.blood")]
    versions = {re.search(r'version: "([^"]+)"', text).group(1) for text in packages}
    shown = re.search(r'VERSION: str = "([^"]+)"', (BLOOD / "os/utils/buildinfo.blood").read_text(encoding="utf-8"))
    assert versions == {shown.group(1)}
