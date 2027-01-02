<p align="center">
  <img src="docs/brand/logo.svg" width="560" alt="Blood OS: a red drop with a face, next to the name">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--only-blue.svg" alt="License: GPL v3"></a>
  <img src="https://img.shields.io/badge/platform-x86__64%20UEFI-lightgrey" alt="Platform: x86_64 UEFI">
  <img src="https://img.shields.io/badge/language-Blood-red" alt="Language: Blood">
  <img src="https://img.shields.io/badge/tested-QEMU%2C%20one%20PC%20briefly-orange" alt="Tested: QEMU, one PC briefly">
</p>

**Blood OS is a port of [Mind OS](https://github.com/AndriiDiakun/mind_os) by Andrii Diakun from Rust to the [Blood](https://github.com/anomalyco/blood) programming language.** It is not the original project and not endorsed by its author.

It is an experimental 64-bit operating system: one UEFI file starts a computer with no other system underneath, reads its disks and USB devices, runs programs in separate memory, and can chat with a local language model.

> Українською: [README.uk.md](README.uk.md)

![The start screen: Kraplia the drop, half full, above the name Blood OS, a progress bar and four stages](docs/screenshots/boot.png)

*Blood OS 0.1.0 in QEMU. The drop fills up as the system starts.*

## Who made what

| | Mind OS (the original) | Blood OS (this port) |
|---|---|---|
| Author | **Andrii Diakun**, author, architect and sole developer of Mind OS and MindLM ([ORCID](https://orcid.org/0009-0001-5573-1885)) | **Andrii Trybynenko** ([ORCID](https://orcid.org/0009-0008-6762-3671)) |
| Work | Idea, architecture, all features, the inference engine, measurements on real machines | Translation to Blood, the layer that lets Blood run on bare hardware, security changes, tests in QEMU, name and look |
| Repository | [AndriiDiakun/mind_os](https://github.com/AndriiDiakun/mind_os) | [tamer1an/blood_os](https://github.com/tamer1an/blood_os) |
| To cite | [10.5281/zenodo.25729381](https://doi.org/10.5281/zenodo.25729381) (1.1.0), [10.5281/zenodo.25349303](https://doi.org/10.5281/zenodo.25349303) (all versions) | [10.5281/zenodo.25901347](https://doi.org/10.5281/zenodo.25901347) (0.5.0), [10.5281/zenodo.25901348](https://doi.org/10.5281/zenodo.25901348) (report), [CITATION.cff](CITATION.cff) |

The port follows Mind OS 1.1.0. It was written in December 2026 with Claude Code, an AI programming assistant.

## What works

- **Start:** its own UEFI loader, several processor cores, a recovery console (hold **F11** while it starts).
- **Disks:** ATA, AHCI, NVMe and USB sticks; FAT16, FAT32 and exFAT for reading and writing, NTFS for reading.
- **Devices:** USB keyboards, mice, hubs and drives on all four kinds of controller; PS/2; I2C touchpads.
- **Programs:** each in its own memory, with limited rights; a failing one is stopped and the system goes on.
- **Terminal:** a shell, a text editor, a pager, copy and paste, English and Ukrainian.
- **Network, first steps:** `net on`, `ping` and `get http://...` with a USB Ethernet adapter that follows the CDC standard. It is off until you turn it on, and there is no `https://` and no Wi-Fi.
- **Linux inside, new:** `linux` starts a small Linux in a virtual machine, like WSL 2, with Node-RED and the browser Ladybird; Chromium and Rust are options. `login on` opens Blood OS only after signing in there. It needs Intel VT-x or AMD-V and has run only in QEMU.
- **A home centre, new:** the image `home` adds Home Assistant, with Node-RED and Grocy in its sidebar and one sign-in for everything. It reaches devices in the network, but not Zigbee, Z-Wave or Bluetooth sticks.
- **Local models:** MindLM reads GGUF files and answers without a network or a graphics card.

The full list is in [FEATURES.md](FEATURES.md). It is not a replacement for Linux or Windows: there is no sound and no desktop, and the only browser runs in the Linux inside.

<p align="center">
  <img src="docs/screenshots/home.png" width="49%" alt="Recovery console: processor, memory, drives, USB and recent events, with buttons below">
  <img src="docs/screenshots/about.png" width="49%" alt="The about command: licence, both authors and links to both repositories">
  <img src="docs/screenshots/home-assistant.png" width="60%" alt="Home Assistant in the Linux inside, with Grocy and Node-RED in its sidebar">
</p>

## What it was tested on

**QEMU with OVMF firmware, and short starts on two real computers.**

On 1 January 2027 version 0.2.0 started from a USB stick on a desktop PC with MSI firmware. A 98-second video shows the screen, a USB keyboard, the mouse pointer, `help` and `reboot` working. Two things went wrong: typed letters came late or got lost, and the stick was not recognized as the boot drive, so no log could be saved. Version 0.2.1, started on the same PC that day, no longer lags. The stick then held the log of the UEFI stage but not `BOOT.LOG`, so the kernel most likely still does not recognize it. On 2 January 2027 version 0.2.1 also started on a Steam Deck (AMD) in a dock: screen, USB keyboard and `hwtest` worked and the built-in SSD was found, but the same stick was not recognized there either. Version 0.5.0, which gives this model of stick more time, started on the same Steam Deck that day and recognized the stick as the boot drive; it has not been tried on the desktop PC yet. The Steam Deck's screen is built in sideways, so the picture lies on its side there; the command `rotate right` turns it, which has been tried in QEMU only. Files, programs, network and AI models have not been tried on real hardware.

| Check | Where |
|---|---|
| Unit tests, with damaged file systems, partition tables, USB, HID and ACPI data | `blood/`, `make test` |
| Start with three processors | `blood/tools/boot_test.py` |
| Using the system through keyboard, mouse and screen: every kind of disk and USB controller, installing, editing, 30,000 bad system calls, a small model | `blood/tools/vm_test.py` |
| Linux inside: starting, both browsers, signing in, the lock, a crash, Rust, Home Assistant and its way out, and Node-RED, Home Assistant and Grocy seen from another computer | `blood/tools/linux_test.py`, `linux/check/run` |

The one speed that was compared: outside the system, as a Linux program, the engine reached 15.6 tokens per second with Qwen2.5-Coder 0.5B where the Rust version reached 18.0 (one machine, one run). Details are in [the report](docs/REPORT.md).

Mind OS itself has run on four real machines. Those results, photos and speeds are **upstream results of the Rust version** and are kept, unchanged and marked, in [docs/upstream](docs/upstream/README.md).

## Build it

There is no ready-made image yet. You need Docker, Python 3 with `rich`, and QEMU with OVMF to try it in a window.

```powershell
python run.py --status  # are Docker, QEMU and OVMF there?
python run.py --build   # the kernel and the programs
python run.py --run     # in a QEMU window
python run.py --dist    # dist/bloodos_usb.img for Rufus or Etcher
python run.py --dist --image full   # with the optional programs; also: mini, --with lua, --without demos
python run.py --dist --image linux  # with Linux, about 1.2 GB; add --with chromium,rust
python run.py --dist --image home   # with Linux and Home Assistant, about 2 GB
```

Without the menu, on Linux:

```sh
docker build -t blood-os-dev blood/tools
blood/tools/dev make -C blood all      # target/blood/BOOTX64.EFI
blood/tools/dev make -C blood test     # unit tests
blood/tools/dev make -C blood vm-test  # uses the system in QEMU; takes long
```

The computer needs a 64-bit Intel or AMD processor and UEFI; Secure Boot has to be off, because the file is not signed. On a real computer, start it from a stick: it is then in safe test mode and writes only to that stick. It has been started on two real computers only, so unplug disks you need if you can. `hwtest` shows what was found and saves it to the stick as `HWTEST.TXT`; `safe off` in the recovery console ends the protection.

`install <drive>` copies the system to an existing EFI partition as `\EFI\BloodOS\BOOTX64.EFI` and adds a boot entry; `uninstall <drive>` removes both. It lives next to Mind OS without touching it.

## Local models

MindLM is Andrii Diakun's inference engine; here it is translated to Blood. It reads single GGUF v3 files of the Qwen2, Qwen3, Llama, Gemma 3, Phi-4 and Mistral families with the tensor types F32, F16, BF16, Q4_0, Q5_0, Q8_0, Q4_K, Q5_K and Q6_K.

```text
chat qwen.gguf -v
```

The model has to fit into memory and runs on one processor core. In the port, two models were run on Linux and a tiny one inside the system; the nine models listed by the original were tested with the Rust version ([upstream measurements](docs/upstream/MEASUREMENTS.md)).

## Security

Translating the kernel file by file turned up 34 defects and weak points, among them ways for a program to stop the machine or to reach what it should not; Blood OS avoids each one, and [the audit](docs/SECURITY-AUDIT.md) lists them with what is still open.

Blood checks indexes and arithmetic while the program runs and stops on a mistake. A stopped kernel is safer than a corrupted one, but it is still a stopped machine. This is an experiment: do not use it where that matters.

`login on` locks the screen, not the data: the stick is not encrypted. Node-RED 5.0.12 itself depends on packages with known weaknesses (54 reports by `npm audit` in January 2027), so open it to your network with `linux start lan` only where you trust the other computers. That connection is not encrypted.

## Look

Kraplia (крапля, "drop") and everything on the screen are drawn by the kernel from circles, curves and flat colours: thick ink outlines, one shaded side, no gradients. The rules, colours and logo files are in [the brand guide](docs/BRAND.md). `theme classic` gives a flat background.

## Documentation

- [docs/REPORT.md](docs/REPORT.md): the technical report about the port ([PDF](docs/report/blood-os-report.pdf)).
- [docs/INTERNALS.md](docs/INTERNALS.md): how the system is built.
- [docs/adr](docs/adr): decisions and what was rejected.
- [docs/SECURITY-AUDIT.md](docs/SECURITY-AUDIT.md): defects found and fixed.
- [docs/REPRODUCE.md](docs/REPRODUCE.md): how to repeat the tests and numbers of the port.
- [docs/upstream](docs/upstream/README.md): the original's report, measurements, vision and pictures, by Andrii Diakun.
- [llms.txt](llms.txt): a short index for AI assistants.

## How to help

The most useful thing is a report from real hardware: the processor, the board or laptop, what works and what does not, and `HWTEST.TXT` and `BOOT.LOG` from the stick. Please open an [issue here](https://github.com/tamer1an/blood_os/issues) for anything in the port, not in the original project, whose author does not support this version.

Ideas for the system itself belong to [Mind OS](https://github.com/AndriiDiakun/mind_os).

## License

Mind OS and MindLM: Copyright (C) 2026 Andrii Diakun. Blood port: Copyright (C) 2026 Andrii Trybynenko.

The code is licensed under the **GNU General Public License, version 3 only** ([LICENSE](LICENSE)), like the original. The report on the port, the logo and the screenshots are under **CC BY 4.0**. [NOTICE](NOTICE) says what was changed, and [LICENSES.md](LICENSES.md) lists every part with its author. There is no warranty.

The name Mind OS and its logo belong to Andrii Diakun and are used here only to name the original. If you publish a changed version of Blood OS, give it its own name too and keep both authors; [FORKING.md](FORKING.md) has the original project's rules.
