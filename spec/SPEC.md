# Spec: Mind OS in Blood — V1

Status: implemented in December 2026; only tested in QEMU. Approval gate: the owner of this fork approved the work up front and asked for
no pauses, so the per-phase review stops of the workflow are waived. Everything else applies.

## Objective

Replace the Rust implementation of Mind OS (by Andrii Diakun, GPL-3.0-only) with one written in
[Blood](https://github.com/anomalyco/blood), keep its behaviour, and fix the vulnerabilities found on
the way. Original authorship, licence and notices stay.

## Assumptions

1. "Blood" is Anomaly's language (blood-lang.org), not the unrelated `jkindrix/blood`.
2. The toolchain is pinned to Blood 0.0.28; it is pre-alpha and breaks between releases.
3. Blood has no inline assembly and no mutable globals. A small assembly/C layer (`blood/rt`) stays
   for CPU instructions, interrupt entry and the host symbols the Blood runtime imports.
   It holds no OS policy.
4. The Python tooling (`run.py`, `scripts/`) is not Rust and is kept, retargeted to the new build.

## Commands

    Image:   docker build -t blood-os-dev blood/tools
    Build:   blood/tools/dev make -C blood
    Test:    blood/tools/dev make -C blood test
    Boot:    blood/tools/dev make -C blood boot-test

## Project structure

    blood/rt/       assembly and C: entry, interrupt stubs, runtime host symbols
    blood/<module>  one Blood namespace directory per module of the capability map
    blood/tools/    container, clang wrapper, boot test
    spec/ tasks/    this spec, the capability map, plan and task list

## Code style

    /// Bytes per FAT entry sector covers; `fails` instead of trapping on disk-controlled input.
    pub fn Table.entry(t: Table, cluster: u32) -> u32 fails { FsError } needs { BlockDev } { .. }

- Data from disk, USB, ACPI, GGUF or a syscall is parsed with `fails`, never indexed blindly.
- `std.Unsafe` only in modules that touch hardware or page tables; parsers must not need it.
- Hardware and block I/O are services, so tests replace them with in-memory layers.

## Testing strategy

- Pure modules: `blood test` on the host. Every Rust unit test is ported with its module.
- Hardware modules: QEMU/OVMF boot test asserting on serial output and disk contents.
- Each vulnerability gets a test that fails on the unfixed logic.

## Boundaries

- Always: tests and boot test before each commit.
- Ask first: pushing, opening pull requests, contacting the original author.
- Never: weaken a test to get a pass; claim hardware support that only QEMU has shown.

## Success criteria

1. No `.rs`, `Cargo.toml` or cargo step remains; the image is built from Blood plus `blood/rt`.
2. The image boots under OVMF to the `blood>` shell (`mind>` until the port got its own name); the README command set works.
3. FAT16/32, exFAT and NTFS tests pass; AHCI, NVMe, ATA and USB disks work in QEMU.
4. MindLM loads the test GGUF and produces the same tokens as the Rust engine.
   Result: met for the test GGUF and short greedy answers. Long answers of real models can differ, because the integer
   kernels round differently (ADR 0004).
5. Every finding in `docs/SECURITY-AUDIT.md` is fixed with a test, or listed as accepted with a reason.

## Out of scope (deferred)

- Re-measuring performance on the author's physical machines: not available here.
- New features.
