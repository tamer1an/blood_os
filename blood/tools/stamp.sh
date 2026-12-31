#!/bin/sh
# Names this build: short commit, "-dirty" when the tree has changes, UTC time.
cd "$(dirname "$0")/.." || exit 1
hash=$(git rev-parse --short=7 HEAD 2>/dev/null) || hash=unknown
[ -n "$(git status --porcelain 2>/dev/null)" ] && hash=$hash-dirty
printf '%s %s' "$hash" "$(date -u +%Y-%m-%dT%H:%MZ)"
