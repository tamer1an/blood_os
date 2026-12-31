# ADR 0002: kernel state, hardware access and devices in Blood

Status: accepted, 2026-12-31

## Context

The Rust kernel uses about 140 `static` items, `unsafe` memory access and trait objects for block
devices, filesystems and USB hosts. Blood has no mutable globals and no trait objects, its raw
cells are private to its standard library, and its trait methods may not perform effects.

## Decision

- **Hardware** is one service, `hw.Hw`, implemented in `blood/rt`. A function that touches the
  machine says `needs { hw.Hw }`, directly or through what it calls. Pure code stays pure and visible as such.
- **State** lives in numbered kernel slots. Atomics are slots. Everything else is `hw.Lock<T>`: the
  slot holds a `std.hot` handle, so each access checks the type and is exclusive. A constant names each lock, and
  `os.statics.init` gives every one its first value.
- **Locks leave interrupts alone**, as in the Rust kernel: storage locks are held for whole transfers. State that an
  interrupt handler also uses is taken inside `hw.quiet`, which switches interrupts off.
- **Devices, filesystems and USB hosts are enums** with one dispatching function per operation. Closures
  may perform effects, so callbacks stay closures.
- **Tests** link `blood/hw/host/fake.c`, where slots and memory are real and ports do nothing. Kernel code
  that needs only state and memory can therefore be tested without a machine.

## Alternatives rejected

- One `Kernel` value passed everywhere: interrupt and system call entries cannot receive it.
- State in C structures: loses the type checks that are the reason to use Blood.
- Generic parameters instead of enums: traits cannot do input or output.

## Evidence

`blood test hw` covers reuse, exclusion and wrapping. The boot test takes a lock under QEMU.
