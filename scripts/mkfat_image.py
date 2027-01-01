import struct
from contextlib import contextmanager
from datetime import datetime
from pathlib import PurePosixPath

from scripts.config import APPS_DIR, USER_PROGRAMS
from scripts.modules import SAMPLES, Selection, module_files

SECTOR = 512
SECTORS_PER_CLUSTER = 1
CLUSTER_BYTES = SECTOR * SECTORS_PER_CLUSTER
RESERVED = 32
NUM_FATS = 2
# The smallest size that is still FAT32, which needs 65525 clusters, with a little room.
MIN_SECTORS = 67584
TOTAL_SECTORS = MIN_SECTORS
ROOT_CLUSTER = 2
FSINFO_SECTOR = 1
BACKUP_BOOT_SECTOR = 6


def set_geometry(sectors_per_cluster: int) -> None:
    global SECTORS_PER_CLUSTER, CLUSTER_BYTES
    SECTORS_PER_CLUSTER = sectors_per_cluster
    CLUSTER_BYTES = SECTOR * sectors_per_cluster


# Room for logs and files of the user's own on an image that had to grow.
SPARE_BYTES = 32 * 1024 * 1024
# Above this, clusters of 4 KiB keep the file table short and there are still enough of them for FAT32.
BIG_IMAGE = 512 * 1024 * 1024
# A file on FAT32 is shorter than 4 GiB. The image is put together in memory, so it ends there too.
MAX_IMAGE = 4 * 1024 * 1024 * 1024


@contextmanager
def room_for(sizes: list[int]):
    """An image as small as the format allows, or larger when the files need it."""
    global TOTAL_SECTORS
    before = TOTAL_SECTORS, SECTORS_PER_CLUSTER
    content = sum(size + 4096 + 768 for size in sizes)
    # Two file tables take 8 bytes for a cluster, of 512 bytes or of 4 KiB.
    needed = content + content // 64 + SPARE_BYTES
    if needed >= BIG_IMAGE:
        needed = max(content + content // 512 + SPARE_BYTES, BIG_IMAGE)
    if content > (MIN_SECTORS * SECTOR) * 3 // 4:
        if needed >= MAX_IMAGE:
            raise RuntimeError(f"{needed // 1024 // 1024} MiB do not fit: an image ends at 4 GiB")
        TOTAL_SECTORS = (needed + 1024 * 1024 - 1) // (1024 * 1024) * 2048
        set_geometry(8 if needed >= BIG_IMAGE else 1)
    try:
        yield
    finally:
        TOTAL_SECTORS = before[0]
        set_geometry(before[1])


SHORT_OK = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!#$%&'()-_@^`{}~")

FRAGMENTED_FILES = {"FRAGMENTED.BIN": 129}


def fat_sectors_per_fat() -> int:
    """The smallest table with an entry for every cluster. A larger table leaves fewer clusters, so one size fits."""
    low, high = 1, TOTAL_SECTORS // 2
    while low < high:
        spf = (low + high) // 2
        clusters = (TOTAL_SECTORS - RESERVED - NUM_FATS * spf) // SECTORS_PER_CLUSTER
        if spf * (SECTOR // 4) >= clusters + 2:
            high = spf
        else:
            low = spf + 1
    return low


def data_start() -> int:
    return RESERVED + NUM_FATS * fat_sectors_per_fat()


def total_clusters() -> int:
    return (TOTAL_SECTORS - data_start()) // SECTORS_PER_CLUSTER


def dos_datetime(dt: datetime) -> tuple[int, int, int]:
    date = (dt.year - 1980) << 9 | dt.month << 5 | dt.day
    time = dt.hour << 11 | dt.minute << 5 | dt.second // 2
    return date, time, 0


def lfn_checksum(short11: bytes) -> int:
    s = 0
    for b in short11:
        s = (((s & 1) << 7) + (s >> 1) + b) & 0xFF
    return s


def make_short(long_name: str, used: set[str]) -> str:
    stem, _, ext = long_name.rpartition(".")
    if not stem:
        stem, ext = long_name, ""
    stem_u = "".join(c for c in stem.upper() if c in SHORT_OK)
    ext_u = "".join(c for c in ext.upper() if c in SHORT_OK)[:3]
    if len(stem_u) == len(stem) <= 8 and len(ext_u) == len(ext) <= 3:
        plain = f"{stem_u}.{ext_u}" if ext_u else stem_u
        if plain not in used:
            used.add(plain)
            return plain
    base = stem_u[:6] or "FILE"
    tail = 1
    while True:
        stem_u = f"{base[:7 - len(str(tail))]}~{tail}"
        candidate = f"{stem_u}.{ext_u}" if ext_u else stem_u
        if candidate not in used:
            used.add(candidate)
            return candidate
        tail += 1


def short_name_bytes(short: str) -> bytes:
    stem, _, ext = short.rpartition(".")
    if not _:
        stem, ext = short, ""
    field = (stem[:8].ljust(8) + ext[:3].ljust(3)).encode("ascii")
    if len(field) != 11:
        raise ValueError(f"bad short name {short!r}")
    return field


def utf16_units(name: str) -> list[int]:
    raw = name.encode("utf-16-le")
    return list(struct.unpack(f"<{len(raw) // 2}H", raw))


DEVICE_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"{port}{n}" for port in ("COM", "LPT") for n in range(1, 10))}


def check_name(name: str) -> None:
    """Refuses what FAT or Windows cannot store as the name of a file."""
    bad = sorted({c for c in name if c in '"*/:<>?\\|' or ord(c) < 32 or ord(c) == 127})
    try:
        length = len(utf16_units(name))
    except UnicodeEncodeError:
        raise RuntimeError(f"the name {name!r} is not valid text") from None
    if bad:
        raise RuntimeError(f"the name {name!r} has characters that FAT32 does not allow: {' '.join(map(repr, bad))}")
    if name.split(".")[0].rstrip().upper() in DEVICE_NAMES:
        raise RuntimeError(f"Windows does not allow a file with the name {name!r}")
    if not name or name[-1] in ". " or length > 255:
        raise RuntimeError(f"the name {name!r} is empty, too long, or ends with a dot or a space")


def lfn_entry_count(long_name: str) -> int:
    return (len(utf16_units(long_name)) + 12) // 13


def lfn_entries(long_name: str, checksum: int) -> list[bytes]:
    units = utf16_units(long_name)
    if len(units) % 13:
        units.append(0x0000)
    slots = []
    for start in range(0, len(units), 13):
        chunk = units[start:start + 13]
        chunk += [0xFFFF] * (13 - len(chunk))
        slots.append(chunk)
    slots.reverse()
    offsets = [1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30]
    entries = []
    total = len(slots)
    for i, chunk in enumerate(slots):
        raw = bytearray(32)
        raw[0] = (total - i) | (0x40 if i == 0 else 0)
        raw[11] = 0x0F
        raw[13] = checksum
        for j, off in enumerate(offsets):
            struct.pack_into("<H", raw, off, chunk[j])
        entries.append(bytes(raw))
    return entries


def put_cluster(raw: bytearray, cluster: int) -> None:
    struct.pack_into("<H", raw, 20, cluster >> 16)
    struct.pack_into("<H", raw, 26, cluster & 0xFFFF)


def short_entry(short11: bytes, attr: int, first_cluster: int, size: int, when: tuple[int, int, int]) -> bytes:
    date, time, _ = when
    raw = bytearray(32)
    raw[0:11] = short11
    raw[11] = attr
    struct.pack_into("<H", raw, 14, time)
    struct.pack_into("<H", raw, 16, date)
    struct.pack_into("<H", raw, 18, date)
    struct.pack_into("<H", raw, 22, time)
    struct.pack_into("<H", raw, 24, date)
    put_cluster(raw, first_cluster)
    struct.pack_into("<I", raw, 28, size)
    return bytes(raw)


class Node:
    def __init__(self, name: str, is_dir: bool, data: bytes = b"") -> None:
        self.name = name
        self.is_dir = is_dir
        self.data = data
        self.children: list[Node] = []
        self.parent: Node | None = None
        self.first_cluster = 0
        self.clusters: list[int] = []
        self.dirblob = b""
        self.free_every = 1


def link_parents(node: Node, parent: Node | None) -> None:
    node.parent = parent
    for child in node.children:
        link_parents(child, node)


def entry_slots(node: Node) -> int:
    base = 2 if node.parent is not None else 0
    return base + sum(lfn_entry_count(c.name) + 1 for c in node.children)


def cluster_layout(start: int, count: int, free_every: int) -> list[int]:
    if free_every < 2:
        return list(range(start, start + count))
    clusters: list[int] = []
    offset = 0
    while len(clusters) < count:
        if offset % free_every:
            clusters.append(start + offset)
        offset += 1
    return clusters


def assign_clusters(node: Node, next_free: list[int]) -> None:
    if not node.is_dir and not node.data:
        # An empty file has no clusters, and 0 as its first.
        return
    if node.is_dir and entry_slots(node) > 65536:
        raise RuntimeError("too many files in one folder for FAT32")
    size = entry_slots(node) * 32 if node.is_dir else len(node.data)
    count = max(1, (size + CLUSTER_BYTES - 1) // CLUSTER_BYTES)
    node.clusters = cluster_layout(next_free[0], count, node.free_every)
    node.first_cluster = node.clusters[0]
    next_free[0] = node.clusters[-1] + 1
    if next_free[0] - ROOT_CLUSTER > total_clusters():
        raise RuntimeError("image too small")
    for child in node.children:
        assign_clusters(child, next_free)


def dir_entries_for(node: Node, when: tuple[int, int, int]) -> bytes:
    entries: list[bytes] = []
    if node.parent is not None:
        dot = bytearray(32)
        dot[0:11] = b".          "
        dot[11] = 0x10
        put_cluster(dot, node.first_cluster)
        dotdot = bytearray(32)
        dotdot[0:11] = b"..         "
        dotdot[11] = 0x10
        parent_cluster = node.parent.first_cluster if node.parent.parent is not None else 0
        put_cluster(dotdot, parent_cluster)
        entries.append(bytes(dot))
        entries.append(bytes(dotdot))
    used: set[str] = set()
    for child in node.children:
        short = make_short(child.name, used)
        short11 = short_name_bytes(short)
        if child.is_dir:
            attr, size = 0x10, 0
        else:
            attr, size = 0x20, len(child.data)
        entries.extend(lfn_entries(child.name, lfn_checksum(short11)))
        entries.append(short_entry(short11, attr, child.first_cluster, size, when))
    return b"".join(entries)


def prepare_dirs(node: Node, when: tuple[int, int, int]) -> None:
    if not node.is_dir:
        return
    node.dirblob = dir_entries_for(node, when)
    if len(node.dirblob) > len(node.clusters) * CLUSTER_BYTES:
        raise RuntimeError(f"directory {node.name} too large")
    for child in node.children:
        prepare_dirs(child, when)


def write_fat(fat: bytearray, node: Node) -> None:
    for i, c in enumerate(node.clusters):
        nxt = node.clusters[i + 1] if i + 1 < len(node.clusters) else 0x0FFFFFFF
        struct.pack_into("<I", fat, c * 4, nxt)
    for child in node.children:
        write_fat(fat, child)


def place_data(image: bytearray, node: Node) -> None:
    blob = node.dirblob if node.is_dir else node.data
    for i, c in enumerate(node.clusters):
        chunk = blob[i * CLUSTER_BYTES:(i + 1) * CLUSTER_BYTES]
        lba = data_start() + (c - ROOT_CLUSTER) * SECTORS_PER_CLUSTER
        image[lba * SECTOR:lba * SECTOR + len(chunk)] = chunk
    for child in node.children:
        place_data(image, child)


SAMPLE_FILES = ("BINARY.BIN", "Протокол запуску ядра.txt", "My Long File Name.txt")


def demo_files(config, extra=(), test_files: bool = True, programs: bool = True) -> list[tuple[str, bytes]]:
    efi_path = config.efi_binary()
    efi_bytes = efi_path.read_bytes() if efi_path.is_file() else b""
    binary = bytes(range(256)) * 256
    ukr = (
        "Кирилична назва файлу для перевірки LFN та шрифту.\n"
        "Другий рядок українською мовою.\n"
    ).encode("utf-8-sig")
    lfn = (
        "Кирилична назва файлу для перевірки LFN та шрифту.\n"
        "Другий рядок українською мовою.\n"
        "This English line verifies Latin rendering inside an LFN file.\n"
    ).encode("utf-8-sig")
    readme = "Вітаємо у файловій системі Blood OS!\nПряме читання секторів ATA PIO та FAT працює успішно.\n".encode("utf-8")
    cfg = "OS=blood_os\nVERSION=0.3.0\nARCH=x86_64\nMODE=Ring3\nVFS=FAT32\n".encode("ascii")
    files = [
        ("EFI/BOOT/BOOTX64.EFI", efi_bytes),
        ("README.TXT", readme),
        ("SYSTEM.CFG", cfg),
        ("BINARY.BIN", binary),
        ("Протокол запуску ядра.txt", ukr),
        ("My Long File Name.txt", lfn),
    ]
    if test_files:
        biglog = "\n".join(
            f"line {i:06d}: blood_os streaming cat pager test, heap-safe reading of arbitrarily large FAT files"
            for i in range(5000)
        ).encode("ascii") + b"\n"
        fragmented_line = b"fragmented chain: blood_os follows FAT links across gaps\n"
        fragmented = fragmented_line * (4_000_000 // len(fragmented_line))
        files.append(("BIGLOG.TXT", biglog))
        files.append(("FRAGMENTED.BIN", fragmented))
    for name, attribute in USER_PROGRAMS if programs else ():
        program = getattr(config, attribute)
        if program.is_file():
            files.append((f"{APPS_DIR}/{name}", program.read_bytes()))
    return files + list(extra)


ALWAYS = ("EFI/BOOT/BOOTX64.EFI", "README.TXT", "SYSTEM.CFG")


def check_selection(config, selection: Selection) -> None:
    """Refuses names and sizes that cannot be on an image, before anything is built or read."""
    names = [*ALWAYS, "LICENSES/LICENSE.TXT", "LICENSES/NOTICE.TXT"]
    if SAMPLES in selection.names:
        names += SAMPLE_FILES
    names += [name for module in selection.modules for name, _ in module_files(config, module)]
    for path in selection.extra:
        check_name(path.name)
        names.append(path.name)
    folders = {str(parent).upper() for name in names for parent in PurePosixPath(name).parents}
    taken: set[str] = set()
    for name in names:
        if name.upper() in taken or name.upper() in folders:
            raise RuntimeError(f"two files or folders of the image have the name {name}")
        taken.add(name.upper())
    with room_for([path.stat().st_size for path in selection.extra]):
        pass


def release_files(config, selection: Selection) -> list[tuple[str, bytes]]:
    """The files of an image for a stick: the system, its modules and what the user adds."""
    check_selection(config, selection)
    samples = demo_files(config, test_files=False, programs=False)
    # The licences ask for a copy with every copy of the system.
    files = [(f"LICENSES/{name}.TXT", (config.root_dir / name).read_bytes()) for name in ("LICENSE", "NOTICE")]
    for name, data in samples:
        if name == "SYSTEM.CFG":
            data += f"MODULES={' '.join(selection.names)}\n".encode("ascii")
        if name in ALWAYS or SAMPLES in selection.names:
            files.append((name, data))
    for module in selection.modules:
        for name, source in module_files(config, module):
            files.append((name, source.read_bytes()))
    return files + [(path.name, path.read_bytes()) for path in selection.extra]


def build_tree(config, extra=(), base=None, test_files: bool = True) -> Node:
    root = Node("", True)
    files = demo_files(config, test_files=test_files) if base is None else list(base)
    for path, data in files + list(extra):
        parts = path.split("/")
        node = root
        for part in parts[:-1]:
            child = next((c for c in node.children if c.is_dir and c.name.upper() == part.upper()), None)
            if child is None:
                child = Node(part, True)
                node.children.append(child)
            node = child
        leaf = Node(parts[-1], False, data)
        leaf.free_every = FRAGMENTED_FILES.get(path, 1)
        node.children.append(leaf)
    return root


def build_vbr() -> bytes:
    spf = fat_sectors_per_fat()
    vbr = bytearray(SECTOR)
    vbr[0:3] = b"\xEB\x3C\x90"
    vbr[3:11] = b"MSDOS5.0"
    struct.pack_into("<H", vbr, 11, SECTOR)
    vbr[13] = SECTORS_PER_CLUSTER
    struct.pack_into("<H", vbr, 14, RESERVED)
    vbr[16] = NUM_FATS
    vbr[21] = 0xF8
    struct.pack_into("<H", vbr, 24, 63)
    struct.pack_into("<H", vbr, 26, 16)
    struct.pack_into("<I", vbr, 32, TOTAL_SECTORS)
    struct.pack_into("<I", vbr, 36, spf)
    struct.pack_into("<H", vbr, 40, 0)
    struct.pack_into("<H", vbr, 44, ROOT_CLUSTER)
    struct.pack_into("<H", vbr, 48, FSINFO_SECTOR)
    struct.pack_into("<H", vbr, 50, BACKUP_BOOT_SECTOR)
    vbr[64] = 0x80
    vbr[66] = 0x29
    struct.pack_into("<I", vbr, 67, 0x19991024)
    vbr[71:82] = b"BLOOD_OS   "
    vbr[82:90] = b"FAT32   "
    vbr[510:512] = b"\x55\xAA"
    return bytes(vbr)


def build_fsinfo() -> bytes:
    fsinfo = bytearray(SECTOR)
    struct.pack_into("<I", fsinfo, 0, 0x41615252)
    struct.pack_into("<I", fsinfo, 484, 0x61417272)
    struct.pack_into("<I", fsinfo, 488, 0xFFFFFFFF)
    struct.pack_into("<I", fsinfo, 492, 0xFFFFFFFF)
    fsinfo[510:512] = b"\x55\xAA"
    return bytes(fsinfo)


def build_fs_bytes(config, extra=(), base=None, test_files: bool = True) -> bytearray:
    root = build_tree(config, extra, base, test_files)
    link_parents(root, None)
    assign_clusters(root, [ROOT_CLUSTER])
    when = dos_datetime(datetime.now())
    prepare_dirs(root, when)

    fat = bytearray(fat_sectors_per_fat() * SECTOR)
    struct.pack_into("<I", fat, 0, 0xFFFFFF8)
    struct.pack_into("<I", fat, 4, 0xFFFFFFFF)
    write_fat(fat, root)

    image = bytearray(TOTAL_SECTORS * SECTOR)
    vbr = build_vbr()
    image[0:SECTOR] = vbr
    image[BACKUP_BOOT_SECTOR * SECTOR:(BACKUP_BOOT_SECTOR + 1) * SECTOR] = vbr
    image[FSINFO_SECTOR * SECTOR:(FSINFO_SECTOR + 1) * SECTOR] = build_fsinfo()

    fat_bytes = bytes(fat)
    fat_start = data_start() - NUM_FATS * fat_sectors_per_fat()
    for i in range(NUM_FATS):
        base = (fat_start + i * fat_sectors_per_fat()) * SECTOR
        image[base:base + len(fat_bytes)] = fat_bytes

    place_data(image, root)
    return image


def build_image(out_path, config, extra=(), base=None, test_files: bool = True) -> None:
    image = build_fs_bytes(config, extra, base, test_files)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(image)
    print(f"FAT32 image written: {out_path} ({len(image)} bytes)")


PARTITION_START_LBA = 2048


def build_disk_image(out_path, config, extra=(), signature=0x19991024, base=None, test_files: bool = True) -> None:
    fs = build_fs_bytes(config, extra, base, test_files)
    fs_sectors = len(fs) // SECTOR

    mbr = bytearray(SECTOR)
    struct.pack_into("<I", mbr, 440, signature)
    entry = bytearray(16)
    entry[0] = 0x80
    entry[1] = 0x01
    entry[2] = 0x01
    entry[4] = 0x0C
    entry[5] = 0xFE
    entry[6] = 0xFF
    entry[7] = 0xFF
    struct.pack_into("<I", entry, 8, PARTITION_START_LBA)
    struct.pack_into("<I", entry, 12, fs_sectors)
    mbr[446:462] = entry
    mbr[510:512] = b"\x55\xAA"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as disk:
        disk.write(mbr)
        disk.write(bytes(PARTITION_START_LBA * SECTOR - len(mbr)))
        disk.write(fs)
    print(f"MBR disk image written: {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    from scripts.config import get_default_config

    cfg = get_default_config()
    build_image(cfg.fat_disk_image, cfg)
