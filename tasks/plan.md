# Implementation plan: Mind OS in Blood

Source spec: spec/SPEC.md. Decisions: docs/adr/. The Rust tree stays bootable and is the reference
until cutover; the Blood tree grows beside it and must boot at every commit that touches the kernel.

| Risk | Impact | Mitigation |
|---|---|---|
| Pre-alpha compiler miscompiles or rejects code | High | pin 0.0.28; boot test per slice; port unit tests |
| Blood runtime state shared across cores and contexts | High | per-context emulated TLS before SMP is enabled |
| Checked arithmetic traps where release Rust wrapped | Med | `@overflow(wrap)` only where wrapping is intended |
| Trap inside an interrupt handler | High | trap path must not allocate; halts with a report |
| MindLM slower than the AVX2 Rust kernels | Med | user code is built with SSE/AVX; compare with Rust |
| Blood slab reserves 1-2 MiB chunks | Low | measure; README promises ~10 MiB |
