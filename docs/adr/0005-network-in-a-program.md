# ADR 0005: the network stack is a program, written for this system

Status: accepted, 2026-12-31

## Context

Everything that comes from a network is hostile until proven otherwise, and a trap in the kernel stops the machine.
The first version needs little: an address, a name, one page over HTTP.

## Decision

- The kernel only moves frames, for a program with `CAP_NET`. All parsing happens in Ring 3, in a program that runs for
  the length of one command. A packet that finds a mistake ends that command.
- The program is part of the kernel image, so that a file on a disk cannot take its place and its rights.
- The protocols are pure functions in `blood/net`, tested with random and damaged input.
- The network is off after every start. There are no listening ports.
- The first driver is for CDC-ECM, a published standard that QEMU offers too.

## Alternatives rejected

- curl: needs a C library, sockets, threads or `poll`, and a TLS library. The system has none of them.
- lwIP or another C stack: less to write, but C code would then read hostile input.
- The stack in the kernel, as larger systems have it: only worth it once several programs use the network at once.
- Drivers for the chips of common adapters (Realtek, ASIX): more adapters would work, but nothing here could test them.

## Consequences

- One command at a time uses the network, and connections do not outlive it.
- Without TLS nothing secret may be sent. BearSSL is the candidate, as it needs neither a C library nor memory
  allocation.
- Nobody has tried it with a real adapter.
