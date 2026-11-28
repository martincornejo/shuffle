"""Manage music on an iPod shuffle (2nd generation) without iTunes.

The shuffle only reads iPod_Control/iTunes/iTunesSD: an 18-byte header
followed by one 558-byte entry per song (file path, type, flags).
This tool copies audio files onto the device and rewrites that file.

    uv run shuffle list
    uv run shuffle add <file-or-folder> ...
    uv run shuffle remove 3 7-9
    uv run shuffle rebuild
    uv run shuffle backup [--full]
"""
