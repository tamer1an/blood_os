#!/bin/sh
# Inside the build: turns the file tree of one stage into an image, see Dockerfile.
set -eu
mkdir -p /out
name=$(echo "$1" | tr '[:lower:]' '[:upper:]')
case $1 in
  base)
    mksquashfs /base /out/BASE.SQF -comp zstd -Xcompression-level 19 -b 256K -noappend -no-progress -quiet -e etc/resolv.conf etc/hostname etc/hosts ;;
  data)
    # Grows to its full size when it is written; empty at first.
    truncate -s 768M /out/DATA.IMG
    mke2fs -q -t ext4 -L bloodos-data -m 0 -E lazy_itable_init=0,lazy_journal_init=0 -J size=16 /out/DATA.IMG ;;
  *)
    mkdir -p "/diff/$1/layers"
    rsync -aHAX --compare-dest=/base/ --exclude=/var/lib/dpkg --exclude=/var/lib/apt --exclude=/var/cache --exclude=/var/log \
      --include='/usr/share/doc/**/' --include='/usr/share/doc/**/copyright' --exclude='/usr/share/doc/**' --exclude=/usr/share/man --exclude=/etc/ld.so.cache --exclude=/tmp --exclude=/proc --exclude=/sys \
      --exclude=/dev --exclude=/run --exclude=/etc/resolv.conf --exclude=/etc/hostname --exclude=/etc/hosts /new/ "/diff/$1/"
    # Empty folders in the root folders of the apps are places to mount something.
    find "/diff/$1" -mindepth 1 -type d -empty ! -path "/diff/$1/opt/*" -delete
    mkdir -p "/diff/$1/layers" && : > "/diff/$1/layers/$1"
    mksquashfs "/diff/$1" "/out/$name.SQF" -comp zstd -Xcompression-level 19 -b 256K -noappend -no-progress -quiet
    rm -rf "/diff/$1" ;;
esac
