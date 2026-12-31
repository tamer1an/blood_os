# Where the Blood port stands

Done: everything the Rust version had runs in Blood, and the Rust code is gone (its last commit is the parent
of the commit that removed it). Architecture: `docs/INTERNALS.md` and `docs/adr/`. Defects found: `docs/SECURITY-AUDIT.md`.

Not done:
- Real hardware. Nothing but QEMU has run the port. I2C touchpads have only unit tests, because QEMU has none.
- Replies inside the USB storage and controller drivers were reviewed, not fuzzed.
- Running out of kernel heap halts the machine.
- The engine is about 13% slower than in Rust on a CPU with AVX2; speed inside Blood OS was not measured with KVM.
- Upstream does not know about the defects in the audit yet.
