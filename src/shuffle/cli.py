"""Command line interface: find the iPod, copy files, back up, edit the song list."""

import argparse
import random
import shutil
import string
import sys
from datetime import datetime
from pathlib import Path

import shuffle
from shuffle.itunessd import FILE_TYPES, Entry, db_path, read_db, write_db


def find_ipod(explicit: str | None) -> Path:
    candidates = [Path(explicit)] if explicit else [Path(f"{c}:/") for c in string.ascii_uppercase]
    for root in candidates:
        if db_path(root).is_file():
            return root
    sys.exit("No iPod shuffle found (looked for iPod_Control/iTunes/iTunesSD). Use --ipod X:")


def backup(root: Path, backup_dir: Path, full: bool, quiet: bool = False) -> None:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest, n = backup_dir / stamp, 1
    while dest.exists():
        n += 1
        dest = backup_dir / f"{stamp}-{n}"
    src = root / "iPod_Control" / ("" if full else "iTunes")
    shutil.copytree(src, dest / ("iPod_Control" if full else "iTunes"))
    if not quiet or full:
        print(f"Backed up {src} -> {dest}")


def save(root: Path, header: bytes, entries: list[Entry], backup_dir: Path) -> None:
    backup(root, backup_dir, full=False, quiet=True)
    write_db(root, header, entries)
    print(f"Wrote iTunesSD with {len(entries)} songs.")


def local_path(root: Path, ipod_path: str) -> Path:
    return root / ipod_path.lstrip("/")


def describe(file: Path) -> str:
    try:
        import mutagen

        tags = mutagen.File(file, easy=True)
        if tags:
            artist = (tags.get("artist") or ["?"])[0]
            title = (tags.get("title") or [file.stem])[0]
            return f"{artist} - {title}"
    except Exception:
        pass
    return file.name


def cmd_list(root: Path, _args) -> None:
    _, entries = read_db(root)
    for i, e in enumerate(entries, 1):
        f = local_path(root, e.path)
        mark = "" if f.exists() else "  [MISSING]"
        print(f"{i:4}  {describe(f) if f.exists() else e.path}{mark}")
    print(f"{len(entries)} songs, {shutil.disk_usage(root).free / 2**20:.0f} MB free")


def audio_files(sources: list[str]) -> list[Path]:
    files = []
    for s in map(Path, sources):
        found = sorted(s.rglob("*")) if s.is_dir() else [s]
        files += [f for f in found if f.is_file() and f.suffix.lower() in FILE_TYPES]
    return files


def new_ipod_path(root: Path, ext: str) -> str:
    music = root / "iPod_Control" / "Music"
    folders = sorted(d for d in music.glob("F*") if d.is_dir()) or [music / "F00"]
    folder = min(folders, key=lambda d: len(list(d.glob("*"))) if d.exists() else 0)
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        name = "".join(random.choices(string.ascii_uppercase, k=4)) + ext.lower()
        if not (folder / name).exists():
            return "/" + (folder / name).relative_to(root).as_posix()


def cmd_add(root: Path, args) -> None:
    files = audio_files(args.sources)
    if not files:
        sys.exit("No playable files found (mp3, m4a, m4b, aac, wav).")
    needed, free = sum(f.stat().st_size for f in files), shutil.disk_usage(root).free
    if needed > free - 2**20:
        sys.exit(f"Not enough space: need {needed / 2**20:.0f} MB, {free / 2**20:.0f} MB free.")
    header, entries = read_db(root)
    for f in files:
        dest = new_ipod_path(root, f.suffix)
        shutil.copy2(f, local_path(root, dest))
        entries.append(Entry(dest))
        print(f"  + {f.name}")
    save(root, header, entries, args.backup_dir)


def parse_indices(specs: list[str], count: int) -> set[int]:
    picked = set()
    for spec in specs:
        lo, _, hi = spec.partition("-")
        for n in range(int(lo), int(hi or lo) + 1):
            if not 1 <= n <= count:
                sys.exit(f"No song number {n} (1-{count}).")
            picked.add(n - 1)
    return picked


def cmd_remove(root: Path, args) -> None:
    header, entries = read_db(root)
    drop = parse_indices(args.numbers, len(entries))
    files = [local_path(root, entries[i].path) for i in sorted(drop)]
    for f, i in zip(files, sorted(drop)):
        print(f"  - {describe(f) if f.exists() else entries[i].path}")
    # Update the list first: if this fails, no file has been deleted yet.
    save(root, header, [e for i, e in enumerate(entries) if i not in drop], args.backup_dir)
    for f in files:
        f.unlink(missing_ok=True)


def cmd_rebuild(root: Path, args) -> None:
    """Sync iTunesSD with what is actually in iPod_Control/Music."""
    header, entries = read_db(root)
    kept = [e for e in entries if local_path(root, e.path).exists()]
    known = {e.path.lower() for e in kept}
    music = root / "iPod_Control" / "Music"
    added = [
        Entry("/" + f.relative_to(root).as_posix())
        for f in audio_files([str(music)])
        if "/" + f.relative_to(root).as_posix().lower() not in known
    ]
    print(f"{len(entries) - len(kept)} missing removed, {len(added)} new found.")
    save(root, header, kept + added, args.backup_dir)


def main() -> None:
    p = argparse.ArgumentParser(
        prog="shuffle", description=shuffle.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--ipod", help="drive or folder of the iPod (default: auto-detect)")
    p.add_argument("--backup-dir", type=Path, default=Path("backups"), help="where backups go (default: ./backups)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="show songs in play order")
    a = sub.add_parser("add", help="copy files/folders onto the iPod")
    a.add_argument("sources", nargs="+")
    r = sub.add_parser("remove", help="delete songs by number from 'list' (e.g. 3 7-9)")
    r.add_argument("numbers", nargs="+")
    sub.add_parser(
        "rebuild",
        help="fix the song list after editing iPod_Control/Music by hand",
        description="Drop songs whose file is gone and append files not yet listed. "
        "Copies or deletes no music.",
    )
    b = sub.add_parser("backup", help="back up the database (--full: all music too)")
    b.add_argument("--full", action="store_true")
    args = p.parse_args()

    root = find_ipod(args.ipod)
    commands = {"list": cmd_list, "add": cmd_add, "remove": cmd_remove, "rebuild": cmd_rebuild}
    if args.cmd == "backup":
        backup(root, args.backup_dir, args.full)
    else:
        commands[args.cmd](root, args)
