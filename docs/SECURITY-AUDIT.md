# Security audit

34 entries, found in the Rust kernel of Mind OS 1.1.0 while porting it: defects, weak points and hardening. The
Blood port avoids each of them. Numbers name entries, not commits, and stay the same when an entry changes.
Checked in QEMU and with unit tests only, not on hardware.

1. exFAT ignored the valid data length, so stale disk contents could be read.
2. AHCI write commands never set the Write bit.
3. AHCI DMA went into caller memory, also after a timeout.
4. NVMe reused DMA slots after a timeout.
5. xHCI transfer rings could be used after being freed.
6. Reattaching USB storage used up slots without a limit.
7. NVMe command identifiers wrapped into live ones.
8. No `swapgs` on entry: a program could stop the kernel.
9. A program's MXCSR was carried into the kernel on system calls, interrupts and exceptions, and its AC flag on
   interrupts, exceptions and `int 0x80` system calls. While AC is set, SMAP does not protect. The SYSCALL
   instruction already cleared AC, TF and DF through SFMASK.
10. All non-writable sections of the kernel image (code and constants) were mapped in user page tables, for the
    kernel only, besides the GDT, IDT, TSS, entry stacks and per-CPU entry data. Writable `.data` and `.bss` were
    not mapped as sections, only the pages that hold the IDT, read-only. Of the image, now only `.entry` is
    mapped.
11. `make_executable` dropped NX on 512 pages.
12. The kernel image was writable and executable, with CR0.WP off.
13. Hardening, not a defect: SYSRET is replaced by IRETQ. Mind OS already checks the return address before
    SYSRET.
14. Single-stepping in a program flooded the log.
15. The spurious interrupt handler tested the wrong register.
16. The x2APIC ICR was written in two halves.
17. The IOAPIC level flag used bit 14 instead of 15. The function that masks a line also used bit 15 instead of
    16 and left out the offset of the redirection table, but nothing calls it in 1.1.0.
18. A pid could be reused while its old process still ran; now tickets.
19. A wake-up could be lost while waiting.
20. Edit and pager jobs were queued before the process was put back.
21. Programs could exhaust the kernel heap with write buffers.
22. ASLR came only from the time stamp counter; RDRAND is mixed in.
23. IOAPIC entries were written in the wrong order.
24. ATA drive numbers could collide with those of other controllers.
25. The GOP mode was not checked against the framebuffer size.
26. Withdrawn: it concerned the port's own font decoder, not Mind OS.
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

Entries 9, 10, 13 and 17 were made more exact and 26 was withdrawn on 1 January 2027, after comments by Andrii
Diakun, the author of Mind OS.
