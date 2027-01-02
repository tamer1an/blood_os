# Tasks

- [x] Prove Blood boots under UEFI (ADR 0001)
- [x] 1 rt + build: `make` gives BOOTX64.EFI, boot test asserts on serial output
- [x] 2 common, with its Rust tests ported
- [x] 3 fs parsers and VFS on memory disks, with the Rust tests, corruption tests; audit findings fixed
- [x] 4 user: ELF loader and rights (pure), with tests; audit findings fixed
- [x] 5 boot: GOP framebuffer, memory map, ExitBootServices
- [x] 6 memory: frames, paging, heap
- [x] 7 interrupts: GDT/IDT, exceptions, timer
- [x] Checkpoint: own kernel running after ExitBootServices with a timer tick
- [x] 8 utils: ACPI, AML, CMOS, logs
- [x] 9 storage: PCI, ATA, AHCI, NVMe
- [x] 10 fs on real block devices, BOOT.LOG written
- [x] 11 input: PS/2, HID core
- [x] 12 console
- [x] Checkpoint: recovery console usable in QEMU
- [x] 13 user processes, syscalls, scheduler, SMP, KPTI
- [x] 14 usb
- [x] 15 i2c hid
- [x] 16a mindlm core, scalar kernels, with its Rust tests ported
- [x] 16b mindlm in the kernel, SIMD kernels, token parity with Rust
- [x] 17 programs
- [x] 18 install
- [x] 19 cutover: build, CI, docs, remove Rust
- [x] 20 final review and security audit

## Linux inside Blood OS (0.4.0), see spec/SPEC-linux-guest.md

- [x] Virtual CPU in the kernel, devices in Ring 3, Linux 6.18 starts
- [x] Guest files with pinned versions: Debian 13, Node.js, Node-RED, Ladybird; Chromium and Rust as options
- [x] Screen, keyboard and mouse, Ctrl+Alt+B, `linux <command>`, `login on`
- [x] Images: `--image linux`, `--with chromium,rust`; a stick keeps `DATA.IMG`
- [x] Tests: `linux_test.py`, and Puppeteer from a second container with a reference picture
- [ ] Find out why the guest's kernel crashed twice while starting, see ADR 0007; `linux_test.py often` keeps the evidence
- [ ] Try it on a real PC: VT-x on in the firmware, 1.2 GB stick, wired USB adapter
- [x] AMD processors (SVM), on QEMU's imitation of one: test `amd` (ADR 0009)
- [ ] Linux inside on a real AMD processor, the Steam Deck: the owner saw the system work there on 2 January 2027; `HWTEST.TXT` and `BOOT.LOG` of that start are still to be saved
- [ ] Two processors can mix their lines on the serial port (the wait in `os/utils/serial.blood` is short on purpose), so a test may miss a mark: seen once, in `lan`
- [ ] Not planned yet: more than one virtual CPU, containers inside Linux

## Home Assistant inside Linux (0.5.0), see spec/SPEC-home.md

- [x] Home Assistant, Node-RED and Grocy behind one sign-in, as the module `home` and the image `home`
- [x] Fresh look at the sign-in: 15 findings, 13 fixed, 2 reduced and described in ADR 0008
- [ ] Try it on a real PC, with a real device in the network
- [ ] Next, if wanted: an MQTT broker; an address of its own for Grocy; HTTPS in the local network

## Ideas after reading seb8rx/bloodos (2 January 2027)

An independent system in Blood with nearly the same name. It has no licence of its own, so nothing is copied; these would be written
from hardware documentation.

- [ ] A driver for the network card inside the PC. First see in `hwtest` which one it is
- [ ] Processor temperature in `hwtest`
- [ ] A short beep from the PC speaker, for example when a long copy ends
- [ ] German keyboard layout
- Not wanted: a desktop, a file system of its own, and a start through Limine; the UEFI start works

## Images made of modules (0.3.0)

- [x] `mini`, `core` and `full`, single modules, files of the user's own, an image that grows
- [x] `lua` and `view`, with pinned packages and their licences on the image
- [x] Two reviews by fresh readers, one of them Gemini, then all scenarios in QEMU
- [ ] Test the tools on Windows in CI
- [ ] Try `core` and `full` on the real PC
- [x] Tab key: also complete the names of programs in `APPS`, files and folders

## After the first start on a real PC (1 January 2027, 0.2.0)

- [x] Silent hub holds up the keyboard: reproduced in QEMU, fixed, `silent_hub`
- [x] Stick `090c:1000` needs pauses: same failure on the MSI PC and the Steam Deck (0.2.1), imitated in QEMU, fixed, `tired_stick`, `unknown_tired_stick`, `dead_stick`
- [x] That fix with the real stick on the Steam Deck (2 January 2027, 0.5.0): recognized as the boot drive
- [ ] That fix on the MSI PC
- [x] Turn the picture on screens that are built in sideways: `rotate`, kept in `SCREEN.CFG`; `rotate`, `rotate_panel`, `turned_flip`, `turned_right`
- [ ] Try `rotate right` on the Steam Deck
- [ ] Turn the places a touch screen reports, too; those of a touchpad must stay as they are
- [x] Slow boot stick is never asked again: reproduced in QEMU, fixed, `slow_stick`
- [x] Name the longest wait in `hwtest`, so that a photo is enough
- [x] Tried and dropped: keyboard idle rate 0. No difference in typing during waits of 0.3 to 1 s
- [x] Start 0.2.1 on the same PC (17:00): typing is quick
- [ ] The stick holds `BLOODOS.LOG` from that start, but no `BOOT.LOG` or `HWTEST.TXT`: the kernel most likely still
  does not recognize it. Needed: photos of `hwtest`, and of `usb` and `log` in the recovery console
- [ ] GGUF: version 1 passes the version check but has 32-bit counts; refuse it by name (same in the original)
- [ ] Noticed: USB 3 hubs need descriptor type 0x2A, and the xHCI slot context does not get its hub flag
