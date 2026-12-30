"""
Deletes old flight logs and recordings, so they don't fill the disk.

Only files with the exact names KOMPAS gives them are ever deleted. Their age
comes from the date in the name, because copying or editing a file changes its
modification time.
"""

import logging
import re
from pathlib import Path
from typing import Optional, Pattern, Union

logger = logging.getLogger(__name__)

_TIME = r"(?P<time>\d{8}_\d{6})"
FLIGHT_LOG = re.compile(rf"flight_{_TIME}(?:_(?P<number>\d+))?\.csv")
RECORDING = re.compile(rf"flight_recording_{_TIME}\.(?:mp4|avi|mov)")
SNAPSHOT = re.compile(rf"snapshot_{_TIME}\.(?:jpg|png)")

PathLike = Union[str, Path]


def remove_old_flight_logs(folder: PathLike, keep: int, just_saved: Optional[PathLike] = None) -> None:
    """Delete all but the ``keep`` newest flight CSVs in ``folder``; 0 keeps all."""
    _remove_old_files(folder, FLIGHT_LOG, keep, just_saved, "flight log")


def remove_old_recordings(folder: PathLike, keep: int, just_saved: Optional[PathLike] = None) -> None:
    """Delete all but the ``keep`` newest recordings, with their metadata, and
    all but the ``keep`` newest snapshots in ``folder``; 0 keeps all."""
    _remove_old_files(folder, RECORDING, keep, just_saved, "recording")
    _remove_old_files(folder, SNAPSHOT, keep, just_saved, "snapshot")


def _remove_old_files(folder: PathLike, pattern: Pattern[str], keep: int,
                      just_saved: Optional[PathLike], kind: str) -> None:
    if keep <= 0:
        return

    # The file just saved counts as the newest one, even if the clock was wrong.
    newest_name = Path(just_saved).name if just_saved else None
    found = []
    try:
        for path in Path(folder).iterdir():
            match = pattern.fullmatch(path.name)
            if match and path.is_file():
                number = int(match.groupdict().get("number") or 0)
                found.append((path.name == newest_name, match["time"], number, path))
    except OSError as e:
        logger.warning(f"Could not look for old {kind}s in {folder}: {e}")
        return

    for *_, path in sorted(found)[:-keep]:
        try:
            path.unlink()
            logger.info(f"Removed old {kind}: {path}")
            metadata = path.with_name(f"{path.stem}_metadata.json")
            if pattern is RECORDING and metadata.is_file():
                metadata.unlink()
                logger.info(f"Removed old recording metadata: {metadata}")
        except OSError as e:
            logger.warning(f"Could not remove old {kind} {path}: {e}")
