# ADR 0003: how Ring 3 programs are built and run

Status: accepted, 2026-12-31

## Context

Blood has no target for Mind OS programs. Its runtime expects Linux and a C library. The kernel loads ELF64
position independent files and has its own system calls.

## Decision

- All programs are one Blood library, built with `--emit staticlib --target linux-x64`. Each program links it
  with `blood/rt/start.S` and `blood/rt/user.c`, and its own entry (`--defsym=user_main=shell_main`); the linker drops
  what the program does not use.
- `user.c` defines the host symbols the runtime imports. What needs threads, signals or shared libraries fails
  the way POSIX allows. Memory comes from `brk`; `mmap` maps model files.
- System calls are the service `user.sys.Sys`, so a function shows that it talks to the kernel, and the parts
  that only compute are tested on the development machine.
- A trap (overflow, index out of range) ends the program with exit code 101. The kernel and the shell go on.
- The numbers of the system calls exist twice, in `os/user/abi.blood` and `user/sys.blood`, because the kernel and
  the programs share only `common`. `tests/test_source_rules.py` compares them.

## Alternatives rejected

- The kernel's recipe (Windows objects): the kernel loads ELF, and programs may use a red zone.
- One library per program: the same code would be compiled five times.

## Evidence

The VM tests run every program, and `torture`, which makes 30000 system calls with bad arguments.
