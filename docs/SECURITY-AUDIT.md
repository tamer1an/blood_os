# Security audit (in progress)

Defects found in the Rust kernel while porting it. The Blood port avoids each of them; the Rust code in
`src/` is unchanged unless noted. Checked in QEMU and with unit tests only, not on hardware.

1. exFAT ignored the valid data length, so stale disk contents could be read (also fixed in Rust).
2. AHCI write commands never set the Write bit.
3. AHCI DMA went into caller memory, also after a timeout.
4. NVMe reused DMA slots after a timeout.
5. xHCI transfer rings could be used after being freed.
6. Reattaching USB storage used up slots without a limit.
7. NVMe command identifiers wrapped into live ones.
8. No `swapgs` on entry: a program could stop the kernel.
9. A program's MXCSR, AC, TF and DF were carried into the kernel.
10. The whole kernel was mapped in user page tables; now only `.entry`.
11. `make_executable` dropped NX on 512 pages.
12. The kernel image was writable and executable, with CR0.WP off.
13. SYSRET is replaced by IRETQ.
14. Single-stepping in a program flooded the log.
15. The spurious interrupt handler tested the wrong register.
16. The x2APIC ICR was written in two halves.
17. The IOAPIC level flag used bit 14 instead of 15.
18. A pid could be reused while its old process still ran; now tickets.
19. A wake-up could be lost while waiting.
20. Edit and pager jobs were queued before the process was put back.
21. Programs could exhaust the kernel heap with write buffers.
22. ASLR came only from the time stamp counter; RDRAND is mixed in.
23. IOAPIC entries were written in the wrong order.
24. ATA drive numbers could collide with those of other controllers.
25. The GOP mode was not checked against the framebuffer size.
26. Damaged font data trapped; the header is validated.
27. The installer took any unreadable `Boot####` for a free one and an unreadable `BootOrder` for an empty
    one, so it could overwrite other systems' boot entries. Installing, starting from the new entry and
    uninstalling are tested with OVMF, not with a real machine's firmware.
28. FAT32: `..` of a folder in the root pointed at the root's cluster instead of 0, and the count of free
    clusters was never updated. `fsck.vfat` rejects both; found by the tests in `blood/tools/vm_test.py`.
29. Programs could take every free page. The kernel now keeps a sixteenth of memory (16 MiB at most).
30. A program started from a disk inherited the rights to restart the machine and to read raw drives. It now
    gets the terminal only.
31. A USB or I2C mouse whose descriptor claims 32 bit movement could overflow the sum of movements, which
    halts a kernel with checked arithmetic. Found by fuzzing.
32. A USB device could declare endpoint 0 as a data endpoint and so share the control pipe's slot.
33. `cp` to the same file by another path (`apps/../x`) emptied the source.
34. The indicator of a program's progress stayed on the screen after the program had ended.
35. FAT took the volume's size from the partition table. `mkfs.vfat` rounds volumes down, so the end of the
    partition could be handed out as clusters past the end of the volume; on small clusters the volume was
    refused as damaged, and the installer could not use such an EFI partition.

Fuzzed without a trap: FAT32, exFAT, NTFS, partition tables, USB, HID, ACPI and AML data (unit tests), and
30000 system calls with bad arguments (`torture` in `blood/tools/vm_test.py`).

Open: running out of kernel heap halts the machine. Replies inside the USB storage and controller drivers were
only reviewed, not fuzzed.
