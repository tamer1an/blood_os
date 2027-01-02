"""What goes on an image besides the system itself: modules, and the named images made of them."""
from dataclasses import dataclass
from pathlib import Path

from scripts.config import APPS_DIR, ProjectConfig

SAMPLES = "samples"
GUEST_DIR = "LINUX"
# What the user changes in Linux. Nothing of ours may replace it on a stick.
GUEST_DATA = "DATA.IMG"


@dataclass(frozen=True)
class Module:
    name: str
    about: str
    # Name on the image, and the file below target/blood/user.
    programs: tuple[tuple[str, str], ...] = ()
    # Folder below modules/ for the ones built there; its files/ goes to the root of the image.
    source: str | None = None
    # Files of the Linux guest below target/linux; they go to LINUX/ on the image.
    guest: tuple[str, ...] = ()
    needs: str | None = None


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
    Module("linux", "Linux with Node.js, Node-RED and the browser Ladybird (linux); needs Intel VT-x",
           guest=("VMLINUZ", "BASE.SQF", "LADYBIRD.SQF", GUEST_DATA)),
    Module("chromium", "the browser Chromium for linux, used instead of Ladybird", guest=("CHROMIUM.SQF",), needs="linux"),
    Module("home", "Home Assistant with Node-RED and Grocy in its sidebar, for linux", guest=("HOME.SQF",), needs="linux"),
    Module("rust", "Rust and Cargo for linux", guest=("RUST.SQF",), needs="linux"),
)
NAMES = tuple(module.name for module in MODULES)

# `mini` is the system alone: the kernel file already holds the shell, the editor and the network program.
# `full` is everything of our own; Linux is a gigabyte of other people's work and has images of its own.
CORE = ("chat", "demos", SAMPLES)
IMAGES = {"mini": (), "core": CORE, "full": tuple(module.name for module in MODULES if not module.guest), "linux": (*CORE, "linux"),
          "home": (*CORE, "linux", "chromium", "home")}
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

    @property
    def has_guest(self) -> bool:
        return any(module.guest for module in self.modules)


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
    for module in MODULES:
        if module.name in chosen and module.needs and module.needs not in chosen:
            raise UnknownModule(f"{module.name} needs the module {module.needs}")
    return Selection(tuple(name for name in NAMES if name in chosen), tuple(Path(path) for path in extra))


def module_files(config: ProjectConfig, module: Module) -> list[tuple[str, Path]]:
    """Where each file of a module goes, and where it comes from."""
    files = [(f"{APPS_DIR}/{name}", config.target_dir / "user" / built) for name, built in module.programs]
    if module.source:
        folder = config.root_dir / "modules" / module.source / "files"
        files += [(path.relative_to(folder).as_posix(), path) for path in sorted(folder.rglob("*")) if path.is_file()]
    files += [(f"{GUEST_DIR}/{name}", config.guest_dir / name) for name in module.guest]
    if module.name == "linux":
        files.append(("LICENSES/LINUX.TXT", config.root_dir / "linux" / "LICENSES.txt"))
    return files
