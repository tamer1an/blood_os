# Capability map: Mind OS in Blood

| Module id | Responsibility | Rust source (lines) | Depends on |
|---|---|---|---|
| rt | entry, CPU instructions, runtime host symbols | asm in 12 files | - |
| common | text, i18n, palette, commands, formatting | common (5.2k) | - |
| boot | UEFI handover, framebuffer, boot screen | main, boot_* (1.6k) | rt, common |
| memory | frames, paging, heap, KPTI | memory (3.2k) | rt |
| interrupts | GDT/IDT, APIC, SMP, preemption, FPU | interrupts, fpu, task (2.4k) | memory |
| utils | ACPI, AML, CMOS, logs, timers | utils (3.2k) | rt |
| storage | PCI, ATA, AHCI, NVMe, block layer | drivers (part) | memory, utils |
| usb | UHCI, OHCI, EHCI, xHCI, hub, MSC, HID | drivers/usb (~11k) | storage |
| input | PS/2, keymaps, HID core, I2C HID | drivers (part) | usb, utils |
| fs | partitions, FAT, exFAT, NTFS, VFS | fs (9.1k) | storage |
| console | terminal, editor, pager, dashboard | terminal, services (6.4k) | boot, input, fs |
| user | ELF loader, processes, syscalls, rights | user (6.3k) | interrupts, fs |
| mindlm | GGUF, tokenizer, kernels, sampler, chat | mindlm-core (20.7k) | - |
| programs | shell, chat, init, session | user/ (3.6k) | user, mindlm |
| install | installer, boot entries | install (0.7k) | fs |
| cutover | build, CI, docs; remove Rust | - | all |

Build order: rt -> common -> boot -> memory -> interrupts, utils -> storage -> fs -> input, usb ->
console -> user -> mindlm -> programs -> install -> cutover
