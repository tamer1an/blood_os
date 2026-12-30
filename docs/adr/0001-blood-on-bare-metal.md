# ADR 0001: running Blood on bare metal

Status: accepted, 2026-12-30

## Context

Blood 0.0.28 has no UEFI or bare-metal target, no inline assembly and no mutable globals.

## Decision

Build with `--emit cdylib --target windows-x64` and a `BLOOD_CC` wrapper that archives the objects
instead of linking a DLL. Link the archive with `blood/rt` using
`lld-link /subsystem:efi_application /nodefaultlib`.

- Windows x64 objects are COFF and use the calling convention UEFI uses. That ABI has no red zone,
  so interrupts cannot corrupt a leaf function's stack.
- `-msoft-float -mno-sse -mno-mmx` keeps kernel code out of the user's FPU state.
- `-femulated-tls` turns thread-local access into a call we implement, so nothing depends on `gs`.
- The runtime imports about 45 host symbols. `blood/rt` defines them; process and thread calls that
  a kernel cannot honour halt with a message instead of returning success.

## Evidence

A spike booted under QEMU/OVMF: Blood printed to serial, grew a `Vec`, formatted strings, called
`ConOut.OutputString` through a firmware pointer, and trapped on an out-of-range index.

## Alternatives rejected

- `linux-x64` static library: ELF, and its code uses the red zone.
- Mixing Blood modules into the Rust kernel: works, but every boundary needs throwaway C glue.
- `lee101/rust2blood`: translates pure functions and simple types; no `unsafe`, traits or statics.

## Consequences

The build relies on Blood's Windows backend, which upstream calls experimental, and on details of its
clang command line. The compiler version is therefore pinned.
