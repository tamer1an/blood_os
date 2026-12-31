#!/usr/bin/env python3
"""Checks that no two kernel globals use the same slot, and that every lock gets a first value.

A global is a `pub const NAME: hw.X = hw.X { slot: N, len: M, .. }`. The slots from 4096 on are
handed out while the kernel runs."""
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).parent.parent)
owner, errors, count = {}, [], 0
statics = (root / "os/statics.blood").read_text()
for path in sorted(root.glob("*/**/*.blood")):
    text = path.read_text()
    space = re.search(r"(?m)^namespace ([\w.]+)", text)
    for m in re.finditer(r"(?m)^(?:pub |priv )?const (\w+): hw\.(\w+)[^=\n]*= [^\n]*\{ slot: (\d+)(?:, len: (\w+))?", text):
        name, kind, first, length = f"{space[1]}.{m[1]}", m[2], int(m[3]), m[4]
        if length and not length.isdigit():
            errors.append(f"{name}: write the number of slots as digits")
            continue
        count += 1
        for slot in range(first, first + int(length or 1)):
            if slot >= 4096:
                errors.append(f"{name}: slot {slot} is above 4095")
            if slot in owner:
                errors.append(f"{name}: slot {slot} belongs to {owner[slot]}")
                break
            owner[slot] = name
        set_here = re.search(rf"\b{m[1]}(\.at\([^)]*\))?\.set\(", text)
        if kind.startswith("Lock") and name.startswith("os.") and f"{name}." not in statics and not set_here:
            errors.append(f"{name}: no first value")
print("\n".join(errors) or f"slots ok: {count} globals, {len(owner)} slots")
sys.exit(bool(errors))
