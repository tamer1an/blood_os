from rich.console import Console
from rich.prompt import Prompt
from scripts.builder import build_modules, build_project, check_project, clean_project
from scripts.config import ProjectConfig
from scripts.logger import log_header, log_info, log_table
from scripts.modules import DEFAULT_IMAGE, IMAGES, select
from scripts.packager import deploy_usb, package_all
from scripts.runner import launch_qemu, prepare_boot_disk, run_system_test

console = Console()


def show_diagnostics(config: ProjectConfig) -> None:
    docker = config.find_docker()
    qemu = config.find_qemu()
    ovmf = config.find_ovmf()
    binary = config.efi_binary()
    rows = [
        ("Docker (Blood toolchain)", "[green]OK[/green]" if docker else "[red]Missing[/red]", str(docker or "Not found")),
        ("QEMU Emulator", "[green]OK[/green]" if qemu else "[red]Missing[/red]", str(qemu or "Not found")),
        ("OVMF UEFI Firmware", "[green]OK[/green]" if ovmf else "[yellow]Missing[/yellow]", str(ovmf or "Not found")),
        ("Release Binary (.efi)", "[green]Built[/green]" if binary.is_file() else "[dim]Not built[/dim]", str(binary if binary.is_file() else "Build required")),
    ]
    log_table("📊 Development Environment Diagnostics", rows)


def print_menu() -> None:
    menu_items = [
        ("1", "🚀 Build and run in QEMU"),
        ("2", "🛠️  Build project"),
        ("3", "🔍 Check code and run unit tests"),
        ("4", "🧪 Run automated boot test"),
        ("5", "🧹 Delete the build directory"),
        ("6", "📊 Show system status and diagnostics"),
        ("7", "📦 Create USB distribution (folder + Rufus/Etcher image)"),
        ("8", "💾 Build and write BOOTX64.EFI + APPS programs to a USB stick"),
        ("0", "🚪 Exit"),
    ]
    console.print("\n[bold cyan]─── Blood OS Control Menu ───[/bold cyan]")
    for key, label in menu_items:
        console.print(f" [bold yellow]{key}[/bold yellow] │ {label}")
    console.print("[bold cyan]──────────────────────────────────────[/bold cyan]")


def ask_selection():
    return select(Prompt.ask("Image", choices=list(IMAGES), default=DEFAULT_IMAGE))


def run_interactive_menu(config: ProjectConfig) -> None:
    log_header("🌌 Blood OS Management Console", "Build, test and run the Bare Metal OS")
    while True:
        print_menu()
        choice = Prompt.ask("\n[bold green]Choose an action[/bold green]", choices=["1", "2", "3", "4", "5", "6", "7", "8", "0"], default="1")
        if choice == "0":
            log_info("Exiting. Goodbye!")
            break
        elif choice == "1":
            if build_project(config) and prepare_boot_disk(config):
                launch_qemu(config)
        elif choice == "2":
            build_project(config)
        elif choice == "3":
            check_project(config)
        elif choice == "4":
            if build_project(config):
                run_system_test(config)
        elif choice == "5":
            clean_project(config)
        elif choice == "6":
            show_diagnostics(config)
        elif choice == "7":
            selection = ask_selection()
            if build_project(config) and (not selection.built_apart or build_modules(config)):
                package_all(config, selection)
        elif choice == "8":
            selection = ask_selection()
            if build_project(config) and (not selection.built_apart or build_modules(config)):
                letter = Prompt.ask("Drive letter (Enter — detect automatically)", default="").strip().upper()
                deploy_usb(config, letter or None, selection)
