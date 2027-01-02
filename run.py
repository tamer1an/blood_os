import argparse
import sys
from scripts.builder import build_guest, build_modules, build_project, check_project, clean_project
from scripts.config import get_default_config
from scripts.menu import run_interactive_menu, show_diagnostics
from scripts.mkfat_image import check_selection
from scripts.modules import DEFAULT_IMAGE, IMAGES, MODULES, UnknownModule, select
from scripts.packager import deploy_usb, package_all
from scripts.runner import launch_qemu, prepare_boot_disk, run_system_test


def main() -> None:
    parser = argparse.ArgumentParser(description="blood_os Build & Test Manager")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--build", action="store_true", help="Build the kernel and the programs")
    action.add_argument("--run", action="store_true", help="Build and launch in QEMU")
    action.add_argument("--check", action="store_true", help="Check the Blood code and run its unit tests")
    action.add_argument("--test", action="store_true", help="Run automated headless QEMU boot test")
    action.add_argument("--dist", action="store_true", help="Package USB distribution into dist/ (folder + Rufus-ready image)")
    action.add_argument("--usb", nargs="?", const="", default=None, metavar="LETTER",
                        help="Build and copy BOOTX64.EFI onto a FAT32 USB stick (auto-detect, or pass a drive letter)")
    action.add_argument("--linux-guest", action="store_true", help="Build only Linux for the module linux, into target/linux")
    action.add_argument("--modules", action="store_true", help="List the modules and the named images")
    parser.add_argument("--image", choices=IMAGES, help="With --dist or --usb: which named image (default: core)")
    parser.add_argument("--with", dest="add", metavar="NAMES", help="With --dist or --usb: modules to add, as in lua,view")
    parser.add_argument("--without", dest="drop", metavar="NAMES", help="With --dist or --usb: modules to leave out")
    parser.add_argument("--add-file", action="append", default=[], metavar="PATH",
                        help="With --dist or --usb: a file of your own, such as a model; the image grows as needed")
    action.add_argument("--clean", action="store_true", help="Delete the build directory")
    action.add_argument("--status", action="store_true", help="Display environment diagnostics")
    args = parser.parse_args()

    config = get_default_config()
    try:
        selection = select(args.image or DEFAULT_IMAGE, args.add, args.drop, args.add_file)
    except UnknownModule as exc:
        parser.error(str(exc))
    if not args.dist and args.usb is None and (args.image or args.add or args.drop or args.add_file):
        parser.error("--image, --with, --without and --add-file go with --dist or --usb")
    for path in selection.extra:
        if not path.is_file():
            parser.error(f"no such file: {path}")
    try:
        check_selection(config, selection)
    except RuntimeError as exc:
        parser.error(str(exc))

    def build_all() -> bool:
        return build_project(config) and (not selection.built_apart or build_modules(config)) \
            and (not selection.has_guest or build_guest(config))

    if args.modules:
        for module in MODULES:
            print(f"{module.name:<9} {module.about}")
        for image, names in IMAGES.items():
            print(f"--image {image:<5} {' '.join(names) or 'the system alone'}")
    elif args.status:
        show_diagnostics(config)
    elif args.clean:
        clean_project(config)
    elif args.check:
        sys.exit(0 if check_project(config) else 1)
    elif args.linux_guest:
        sys.exit(0 if build_guest(config) else 1)
    elif args.build:
        sys.exit(0 if build_project(config) else 1)
    elif args.dist:
        sys.exit(0 if build_all() and package_all(config, selection) else 1)
    elif args.usb is not None:
        sys.exit(0 if build_all() and deploy_usb(config, args.usb or None, selection) else 1)
    elif args.test:
        if build_project(config):
            success = run_system_test(config)
            sys.exit(0 if success else 1)
    elif args.run:
        if build_project(config) and prepare_boot_disk(config):
            launch_qemu(config)
    else:
        run_interactive_menu(config)


if __name__ == "__main__":
    main()
