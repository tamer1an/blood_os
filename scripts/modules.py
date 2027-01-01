"""What goes on an image besides the system itself: modules, and the named images made of them."""
from dataclasses import dataclass
from pathlib import Path

from scripts.config import APPS_DIR, ProjectConfig

SAMPLES = "samples"


@dataclass(frozen=True)
class Module:
    name: str
    about: str
    # Name on the image, and the file below target/blood/user.
    programs: tuple[tuple[str, str], ...] = ()
    # Folder below modules/ for the ones built there; its files/ goes to the root of the image.
    source: str | None = None


MODULES = (
    Module("chat", "local AI chat (chat MODEL)", (("CHAT.MXE", "chat.elf"),)),
    Module(
        "demos",
        "small programs that show and test what the kernel offers",
        (
            ("SMOKE.MXE", "smoke.elf"),
            ("FAULT.MXE", "fault.elf"),
            ("HELLO.MXE", "hello.elf"),
            ("SESSION.MXE", "session.elf"),
            ("INIT.MXE", "init.elf"),
            ("SHELL.MXE", "shell.elf"),
        ),
    ),
    Module(SAMPLES, "files to try names, languages and binary data with"),
    Module("lua", "programs in Lua 5.1 (lua FILE)", (("LUA.MXE", "luarun.elf"),), "luarun"),
    Module("view", "Markdown laid out on the screen (view FILE)", (("VIEW.MXE", "view.elf"),), "view"),
)
NAMES = tuple(module.name for module in MODULES)

# `mini` is the system alone: the kernel file already holds the shell, the editor and the network program.
IMAGES = {"mini": (), "core": ("chat", "demos", SAMPLES), "full": NAMES}
DEFAULT_IMAGE = "core"


class UnknownModule(ValueError):
    pass


@dataclass(frozen=True)
class Selection:
    """The modules of one image, in the order of MODULES, and files of the user's own."""

    names: tuple[str, ...] = IMAGES[DEFAULT_IMAGE]
    extra: tuple[Path, ...] = ()

    @property
    def modules(self) -> tuple[Module, ...]:
        return tuple(module for module in MODULES if module.name in self.names)

    @property
    def label(self) -> str:
        if not self.extra:
            for image, names in IMAGES.items():
                if names == self.names:
                    return image
        return "custom"

    @property
    def suffix(self) -> str:
        """For file names. The core image keeps the names it always had."""
        return "" if self.label == DEFAULT_IMAGE else f"_{self.label}"

    @property
    def built_apart(self) -> bool:
        return any(module.source for module in self.modules)


def _checked(names: list[str]) -> set[str]:
    unknown = sorted(set(names) - set(NAMES))
    if unknown:
        raise UnknownModule(f"unknown module: {', '.join(unknown)} (known: {', '.join(NAMES)})")
    return set(names)


def split_names(text: str | None) -> list[str]:
    return [name.strip().lower() for name in (text or "").split(",") if name.strip()]


def select(image: str = DEFAULT_IMAGE, add: str | None = None, drop: str | None = None, extra=()) -> Selection:
    if image not in IMAGES:
        raise UnknownModule(f"unknown image: {image} (known: {', '.join(IMAGES)})")
    added, dropped = _checked(split_names(add)), _checked(split_names(drop))
    if added & dropped:
        raise UnknownModule(f"both added and left out: {', '.join(sorted(added & dropped))}")
    chosen = (set(IMAGES[image]) | added) - dropped
    return Selection(tuple(name for name in NAMES if name in chosen), tuple(Path(path) for path in extra))


def module_files(config: ProjectConfig, module: Module) -> list[tuple[str, Path]]:
    """Where each file of a module goes, and where it comes from."""
    files = [(f"{APPS_DIR}/{name}", config.target_dir / "user" / built) for name, built in module.programs]
    if module.source:
        folder = config.root_dir / "modules" / module.source / "files"
        files += [(path.relative_to(folder).as_posix(), path) for path in sorted(folder.rglob("*")) if path.is_file()]
    return files
