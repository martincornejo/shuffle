"""Read and write iTunesSD, the song list of the iPod shuffle (2nd generation).

Layout: an 18-byte header (big-endian 3-byte song count first), then one
558-byte entry per song: type at 27..30, UTF-16-LE path at 33..555,
shuffle and bookmark flags at 555 and 556.
"""

from dataclasses import dataclass
from pathlib import Path

HEADER_SIZE = 18
ENTRY_SIZE = 558
PATH_BYTES = 522  # UTF-16-LE, zero padded
FILE_TYPES = {".mp3": 1, ".m4a": 2, ".m4b": 2, ".aac": 2, ".mp4": 2, ".wav": 4}
# Files the firmware regenerates; stale copies don't match a changed song list.
STATE_FILES = ("iTunesShuffle", "iTunesPState", "iTunesStats")


@dataclass
class Entry:
    path: str  # e.g. "/iPod_Control/Music/F00/ABCD.m4a"
    raw: bytes | None = None  # original bytes, kept so per-song settings survive

    def to_bytes(self) -> bytes:
        if self.raw is not None:
            return self.raw
        ext = Path(self.path).suffix.lower()
        is_book = ext == ".m4b"
        e = bytearray(ENTRY_SIZE)
        e[0:3] = ENTRY_SIZE.to_bytes(3, "big")
        e[3:6] = bytes.fromhex("5aa501")
        e[27:30] = FILE_TYPES[ext].to_bytes(3, "big")
        e[30:33] = bytes.fromhex("000200")
        name = self.path.encode("utf-16-le")
        if len(name) > PATH_BYTES:
            raise ValueError(f"path too long: {self.path}")
        e[33 : 33 + len(name)] = name
        e[555] = 0 if is_book else 1  # include in shuffle
        e[556] = 1 if is_book else 0  # remember position
        return bytes(e)


def db_path(root: Path) -> Path:
    return root / "iPod_Control" / "iTunes" / "iTunesSD"


def read_db(root: Path) -> tuple[bytes, list[Entry]]:
    data = db_path(root).read_bytes()
    header, count = data[:HEADER_SIZE], int.from_bytes(data[0:3], "big")
    entries = []
    for i in range(count):
        raw = data[HEADER_SIZE + i * ENTRY_SIZE : HEADER_SIZE + (i + 1) * ENTRY_SIZE]
        path = raw[33:555].decode("utf-16-le").split("\0", 1)[0]
        entries.append(Entry(path, raw))
    return header, entries


def write_db(root: Path, header: bytes, entries: list[Entry]) -> None:
    out = bytearray(header)
    out[0:3] = len(entries).to_bytes(3, "big")
    for e in entries:
        out += e.to_bytes()
    tmp = db_path(root).with_suffix(".tmp")
    tmp.write_bytes(out)
    tmp.replace(db_path(root))
    for name in STATE_FILES:
        (root / "iPod_Control" / "iTunes" / name).unlink(missing_ok=True)
