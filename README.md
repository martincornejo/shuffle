# shuffle

Python CLI tool to manage the music on an **iPod shuffle (2nd generation)** without iTunes.

## Requirements

- [uv](https://docs.astral.sh/uv/) (the first `uv run` installs Python 3.14 and
  `mutagen`)
- An iPod shuffle 2nd gen, connected with its 3.5 mm-to-USB cable and mounted
  as a drive

## Usage

```sh
uv run shuffle list                    # songs in play order, with artist and title
uv run shuffle add <file-or-folder>... # copy music on, appended to the end
uv run shuffle remove 3 7-9            # remove songs by their number in `list`
uv run shuffle rebuild                 # fix the list after editing the Music folder by hand
uv run shuffle backup [--full]         # back up the database (--full: all music too)
uv run shuffle --help                  # help; also `uv run shuffle <command> --help`
```

The iPod is found automatically by looking for `iPod_Control/iTunes/iTunesSD` on
every drive. Use `--ipod E:` to choose a drive.

`rebuild` is only needed if you copied or deleted files in
`iPod_Control/Music` yourself (e.g. in Explorer). It removes songs whose file
is gone and appends files that aren't listed yet. It doesn't copy or delete
any music.

Folders passed to `add` are searched recursively and added in path order.
Supported formats: MP3, AAC/M4A, M4B (audiobooks), WAV. DRM-protected iTunes
purchases (`.m4p`) do not play.

Eject the drive before unplugging the shuffle.

## Backups

Before every change, the database folder `iPod_Control/iTunes` is copied to
`./backups/<timestamp>/` (choose another place with `--backup-dir`). To restore,
copy it back onto the iPod. Music files are only backed up with
`backup --full`. Run that once before your first change.

## How it works

The 2nd-gen shuffle has no screen and ignores song titles. It plays whatever is
listed in one small file, `iPod_Control/iTunes/iTunesSD`. This tool copies audio
files onto the device and rewrites that list.

`iTunesSD` is an 18-byte header followed by one 558-byte entry per song:

| Bytes (in entry) | Field |
|---|---|
| 0–2 | entry size, always 558 |
| 6–8, 15–17 | start / stop time (unused here) |
| 24–26 | volume adjustment |
| 27–29 | file type: 1 = MP3, 2 = AAC, 4 = WAV |
| 33–554 | file path, UTF-16-LE, e.g. `/iPod_Control/Music/F00/ABCD.m4a` |
| 555 | include in shuffle |
| 556 | remember playback position (set for `.m4b`) |

All numbers are big-endian; the header starts with the 3-byte song count.

- Existing entries are kept byte-for-byte, so settings made in iTunes survive.
- New files get iTunes-style names (`Music/Fxx/ABCD.mp3`). `list` reads the real
  titles from the tags.
- `remove` writes the new list before deleting files, so a failure never leaves
  the list pointing at deleted songs.
- After each change, `iTunesShuffle`, `iTunesPState` and `iTunesStats` are
  deleted. They hold the shuffle order, playback position and play counts, sized
  for the old song list; the firmware is expected to recreate them.

Code layout: `src/shuffle/itunessd.py` is the file format, and
`src/shuffle/cli.py` is the command line.

## Limitations

- Only tested with a 2nd-gen shuffle. Other shuffles use different formats
  (the 1st gen is similar, the 3rd and 4th are not).
- Don't mix with iTunes: it doesn't see changes made here and may overwrite them.
- Regenerating the deleted state files (see above) is expected, not yet confirmed
  on hardware. The backups make it reversible.
