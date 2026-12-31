# ADR 0004: one set of integer kernels, linked twice

Status: accepted, 2026-12-31

## Context

The Rust engine has float kernels, integer kernels and AVX, SSE4.1 and scalar versions of them. A CPU without AVX2
takes another path and so gives other answers. Blood has portable vectors but cannot choose a
function by CPU while it runs.

## Decision

- Products of quantized weights always use inputs rounded to 8 bits. The sums within a block are whole numbers and
  therefore the same on every CPU. The kernels use portable vectors of 256 bits.
- The part of `chat` that works on the model is compiled for any x86-64 CPU and for `x86-64-v3` (AVX2, FMA, F16C).
  `blood/rt/chat.c` picks one when the program starts, after asking the CPU and checking that the kernel saves the wide
  registers.
- Scalar versions stay as the reference for the tests.

## Alternatives rejected

- C or assembly kernels: faster to write, but the engine would no longer be Blood.
- AVX2 only: one of the four machines the original was tested on has no AVX2.

## Consequences

- `chat.elf` holds the engine twice (1.4 MB).
- Rounding costs accuracy on old CPUs too, where Rust used floats. Compared with the Rust float kernels over ten
  prompts (SmolLM2 135M), the logits differ by 0.15 RMS; the Rust integer kernels differ by 0.18.
- On the 0.5B model the AVX2 version reaches 15.6 tokens per second where Rust reaches 18.0 (one machine, one run).
