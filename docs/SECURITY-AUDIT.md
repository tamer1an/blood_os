# Security audit

Findings from porting Mind OS from Rust to Blood. Each entry names the original code, what an attacker gains, and the
fix in the port. Testing was in QEMU and on host-side simulated disks only, never on real hardware.

## Trust boundaries

| Boundary | Who controls the data |
|---|---|
| Disk contents: partition tables, FAT, exFAT, NTFS | Anyone who can hand over a USB stick |
| USB, HID and ACPI descriptors | The device or the firmware |
| Program files and system calls | Whoever wrote the program |
| Model files (GGUF) | Whoever made the model |

## Findings

### 1. exFAT files expose deleted data (medium, fixed)

`src/kernel/fs/exfat/file.rs` read `data_len` bytes and ignored the valid data length. Bytes between the two were
never written by the file's owner; the clusters still hold whatever used them before. A program allowed to read such a
file saw contents of deleted files. The port returns zeros there (`blood/os/fs/exfat/file.blood`, test "bytes never
written read as zeros").

## Checked, no defect found

- FAT, exFAT, NTFS and partition parsers: 20,000 rounds of corrupted images per parser in an optimised build, with
  exFAT entry checksums repaired so the damage reaches the code behind them. No trap and no hang; each parser mounts
  more than a quarter of the damaged images, and removing a bounds check in the NTFS or partition parser makes the test
  fail. The FAT and exFAT runs have not been checked with a removed check. `make test` runs 300 rounds.

## Differences that matter

- Integer overflow traps in Blood where a Rust release build wraps. That turns silent corruption into a halt, so every
  sum on untrusted data has to be checked; the corruption tests exist to find the ones that are not.
