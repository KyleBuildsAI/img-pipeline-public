"""Directory watcher for img-pipeline.

Uses *watchdog* to monitor a directory for new image files, then runs
them through the configured processing profile.  A simple debounce
mechanism avoids processing partially-written files.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Callable

from watchdog.events import FileCreatedEvent, FileMovedEvent, FileSystemEventHandler
from watchdog.observers import Observer

from .processor import is_supported

logger = logging.getLogger("img_pipeline.watcher")

# Seconds to wait after a file event before processing, to let writes finish.
DEBOUNCE_SECONDS = 1.5

# Seconds between checks that a file's size has stabilized.
STABLE_CHECK_INTERVAL = 0.5

# Maximum seconds to wait for a file to become stable.
STABLE_TIMEOUT = 30.0


def _wait_for_stable(path: Path, interval: float = STABLE_CHECK_INTERVAL, timeout: float = STABLE_TIMEOUT) -> bool:
    """Block until *path* stops growing, returning True when stable."""
    deadline = time.monotonic() + timeout
    prev_size = -1
    while time.monotonic() < deadline:
        try:
            size = path.stat().st_size
        except OSError:
            return False
        if size == prev_size and size > 0:
            return True
        prev_size = size
        time.sleep(interval)
    logger.warning("Timeout waiting for %s to stabilize", path)
    return False


class _ImageHandler(FileSystemEventHandler):
    """Watchdog handler that queues image files for processing."""

    def __init__(self, callback: Callable[[Path], None]) -> None:
        super().__init__()
        self._callback = callback
        self._timers: dict[str, threading.Timer] = {}
        self._lock = threading.Lock()

    # -- internal -----------------------------------------------------------

    def _schedule(self, path_str: str) -> None:
        path = Path(path_str)
        if not is_supported(path):
            return

        with self._lock:
            existing = self._timers.pop(path_str, None)
            if existing is not None:
                existing.cancel()

            timer = threading.Timer(DEBOUNCE_SECONDS, self._handle, args=(path,))
            timer.daemon = True
            self._timers[path_str] = timer
            timer.start()

    def _handle(self, path: Path) -> None:
        with self._lock:
            self._timers.pop(str(path), None)

        if not path.exists():
            return

        if not _wait_for_stable(path):
            logger.error("File never stabilized, skipping: %s", path)
            return

        logger.info("New image detected: %s", path)
        try:
            self._callback(path)
        except Exception:
            logger.exception("Error processing %s", path)

    # -- watchdog events ----------------------------------------------------

    def on_created(self, event: FileCreatedEvent) -> None:  # type: ignore[override]
        if not event.is_directory:
            self._schedule(event.src_path)

    def on_moved(self, event: FileMovedEvent) -> None:  # type: ignore[override]
        if not event.is_directory:
            self._schedule(event.dest_path)


def watch(
    directory: Path,
    callback: Callable[[Path], None],
    *,
    recursive: bool = False,
) -> Observer:
    """Start watching *directory* for new images.

    *callback* is invoked with the ``Path`` of each new image once the file
    appears stable on disk.

    Returns the running :class:`Observer` instance. Call ``observer.stop()``
    followed by ``observer.join()`` to shut down cleanly.
    """
    directory = Path(directory)
    if not directory.is_dir():
        raise NotADirectoryError(f"Watch target is not a directory: {directory}")

    handler = _ImageHandler(callback)
    observer = Observer()
    observer.schedule(handler, str(directory), recursive=recursive)
    observer.start()
    logger.info("Watching %s for new images ...", directory)
    return observer
