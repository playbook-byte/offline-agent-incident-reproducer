"""Bounded regular-file reads anchored to one caller-selected directory.

Component-wise descriptor traversal rejects symlinks without a resolve/open race.
The root directory and its ancestors are chosen by the caller. This is not a
sandbox against a hostile process that can rewrite trusted regular file contents.
"""

import os
import stat
from pathlib import Path

MAX_FILE_BYTES = 65536


def read_artifact(root: Path, relative: str, limit: int = MAX_FILE_BYTES) -> bytes:
    """Read one UTF-8 regular file without following any manifest-path symlink.

    Absolute paths, parent traversal, empty/dot components, Windows separators,
    special files, hard links and unsupported no-follow platforms are rejected.
    Every descriptor is closed on success or failure. At most limit+1 bytes are read.
    """
    if not isinstance(relative, str) or not relative or len(relative) > 1024:
        raise ValueError("invalid relative artifact path")
    parts = relative.split("/")
    if (
        any(part in ("", ".", "..") for part in parts)
        or "\\" in relative
        or ":" in relative
        or "\0" in relative
    ):
        raise ValueError("artifact must remain inside the selected root")
    if not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise ValueError("safe descriptor traversal is unavailable on this platform")
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, directory_flags)
    try:
        for part in parts[:-1]:
            child = os.open(part, directory_flags, dir_fd=fd)
            os.close(fd)
            fd = child
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            info = os.fstat(file_fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
                raise ValueError("artifact must be a bounded unaliased regular file")
            chunks = []
            remaining = limit + 1
            while remaining:
                chunk = os.read(file_fd, min(remaining, 8192))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            data = b"".join(chunks)
            if len(data) > limit:
                raise ValueError("artifact content limit exceeded")
            data.decode("utf-8")
            return data
        finally:
            os.close(file_fd)
    finally:
        os.close(fd)
