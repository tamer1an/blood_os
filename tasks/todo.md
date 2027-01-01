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

## Images made of modules (0.3.0)

- [x] `mini`, `core` and `full`, single modules, files of the user's own, an image that grows
- [x] `lua` and `view`, with pinned packages and their licences on the image
- [x] Two reviews by fresh readers, one of them Gemini, then all scenarios in QEMU
- [ ] Test the tools on Windows in CI
- [ ] Try `core` and `full` on the real PC
- [ ] Tab key: also complete the names of programs in `APPS`

## After the first start on a real PC (1 January 2027, 0.2.0)

- [x] Silent hub holds up the keyboard: reproduced in QEMU, fixed, `silent_hub`
- [x] Slow boot stick is never asked again: reproduced in QEMU, fixed, `slow_stick`
- [x] Name the longest wait in `hwtest`, so that a photo is enough
- [x] Tried and dropped: keyboard idle rate 0. No difference in typing during waits of 0.3 to 1 s
- [x] Start 0.2.1 on the same PC (17:00): typing is quick
- [ ] The stick holds `BLOODOS.LOG` from that start, but no `BOOT.LOG` or `HWTEST.TXT`: the kernel most likely still
  does not recognize it. Needed: photos of `hwtest`, and of `usb` and `log` in the recovery console
- [ ] GGUF: version 1 passes the version check but has 32-bit counts; refuse it by name (same in the original)
- [ ] Noticed: USB 3 hubs need descriptor type 0x2A, and the xHCI slot context does not get its hub flag
