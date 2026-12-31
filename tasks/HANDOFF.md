# Where the Blood port stands

Works: `blood/tools/dev make -C blood test boot-test` (unit tests; boot in QEMU with 4 CPUs to the ring 3 smoke test).
The console (`os.terminal`, `os.boot_screen`, `os.pointer`, `os.install`) compiles but is **not connected**:
nothing calls it yet, it has never been seen on a screen, and only its helpers have tests.

Next, in order:
1. Port the main loop of `src/kernel/mod.rs` and call it from `blood/kernel/main.blood` instead of halting.
2. Adapt `tasks/parked/pager_tests.blood.txt` to `os.terminal.pager` and move it there.
3. Try input, screenshots and AHCI, NVMe, USB and virtual disks in QEMU.
4. Write the programs of `user/` in Blood. `blood/Makefile` still embeds the ELF files built from Rust.
5. MindLM: SIMD, token parity, a run with a real model. Upstream's tests need the missing `fixtures/nfc_cases.txt`.
6. Remove the Rust code; update CI, README, docs and scripts; credit the fonts (misc-fixed: public domain,
   logisoso: SIL OFL 1.1).
7. Finish `docs/SECURITY-AUDIT.md` and the final review.
