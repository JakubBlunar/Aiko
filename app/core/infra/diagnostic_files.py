"""Retention for the application's own diagnostic files in its data directory."""
from pathlib import Path
import re
import shutil

CRASH_LIMIT = 2 * 1024 * 1024
DUMP_LIMIT = 3
_DUMP = re.compile(r"crash-\d{8}-\d{6}-\d+\.dmp")
_LOG = re.compile(r"(app\.log|prompt-cache\.jsonl|crashlog\.txt)(\.\d+)?")


def _regular(path: Path) -> bool:
    return path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1


def rotate_crash(path: Path, incoming: int = 0) -> None:
    if not _regular(path):
        return
    size = path.stat().st_size
    if not size or size + incoming <= CRASH_LIMIT:
        return
    backup = path.with_suffix(".txt.1")
    if backup.is_symlink() or (backup.exists() and not _regular(backup)):
        return
    # Keep the open faulthandler descriptor valid, including on Windows.
    with path.open("r+b") as active, backup.open("wb") as saved:
        active.seek(max(0, size - CRASH_LIMIT))
        shutil.copyfileobj(active, saved)
        active.truncate(0)


def prune_dumps(directory: Path, keep: int = DUMP_LIMIT) -> None:
    dumps = sorted((p for p in directory.glob("crash-*.dmp") if _DUMP.fullmatch(p.name)
                    and _regular(p)), key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
    for path in dumps[keep:]:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            # A debugger can still have an older dump open on Windows.
            continue


def clear_files(directory: Path) -> int:
    count = 0
    for path in directory.iterdir():
        log = _LOG.fullmatch(path.name)
        if not (log or _DUMP.fullmatch(path.name)) or not _regular(path):
            continue
        if log and not log.group(2):
            # Writers append through open handles. Truncation keeps them usable.
            with path.open("r+b") as handle:
                handle.truncate(0)
        else:
            path.unlink(missing_ok=True)
        count += 1
    return count
