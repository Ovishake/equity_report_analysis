"""GUI logging: JSON lines to stderr (as the CLI does), to a rotating file, and to an in-memory
activity feed that the front ends show while things run.

Principle VIII: records carry IDs and counts only, never filing text. The activity feed shows the
same records in a short human form.
"""
from __future__ import annotations

import collections
import logging
import logging.handlers
import threading
from datetime import datetime
from pathlib import Path

from wcr.log import setup_logging

# Extras shown next to the message in the activity feed (all IDs and counts).
FEED_FIELDS = ("frontend", "run_id", "ticker", "mode", "model", "llm_model", "embed_model", "status",
               "stage", "done", "total", "changes", "abstained", "count", "input_tokens", "output_tokens",
               "candidate_id", "section", "seconds", "gpus", "reason", "error", "collection", "bytes")

_KNOWN = set(logging.LogRecord("", 0, "", 0, "", None, None).__dict__) | {"message", "asctime"}


class ActivityFeed(logging.Handler):
    """Keeps the last N log records as short lines for the screen."""

    def __init__(self, maxlen: int = 200):
        super().__init__(level=logging.INFO)
        self._lines: collections.deque[str] = collections.deque(maxlen=maxlen)
        self._lock = threading.Lock()
        self.version = 0     # bumps on every new line, so a UI can skip redraws

    def emit(self, record: logging.LogRecord) -> None:
        try:
            ts = datetime.fromtimestamp(record.created).strftime("%H:%M:%S")
            extras = {k: v for k, v in record.__dict__.items() if k not in _KNOWN and k in FEED_FIELDS}
            tail = " ".join(f"{k}={v}" for k, v in extras.items())
            source = record.name.removeprefix("wcr.")
            line = f"{ts} {record.levelname:<7} [{source}] {record.getMessage()}" + (f"  {tail}" if tail else "")
            with self._lock:
                self._lines.append(line)
                self.version += 1
        except Exception:      # a log handler must never break the app
            self.handleError(record)

    def lines(self, last: int | None = None) -> list[str]:
        with self._lock:
            items = list(self._lines)
        return items[-last:] if last else items

    def text(self, last: int | None = None, newest_first: bool = True) -> str:
        items = self.lines(last)
        return "\n".join(reversed(items) if newest_first else items)


_feed: ActivityFeed | None = None
_setup_lock = threading.Lock()


def setup_gui_logging(log_dir: str, frontend: str, feed_lines: int = 200,
                      level: int = logging.INFO) -> ActivityFeed:
    """Idempotent: safe to call on every Streamlit rerun or NiceGUI page load.

    - stderr: JSON lines, same format as the CLI (wcr.log.setup_logging)
    - file:   <log_dir>/gui-<frontend>.log, JSON lines, rotated at 5 MB x 5
    - feed:   last `feed_lines` records for the on-screen activity log
    """
    global _feed
    with _setup_lock:
        if _feed is not None:
            return _feed
        setup_logging(level)
        root = logging.getLogger()
        formatter = root.handlers[0].formatter      # the structlog JSON formatter

        Path(log_dir).mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            Path(log_dir) / f"gui-{frontend}.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

        _feed = ActivityFeed(feed_lines)
        root.addHandler(_feed)

        # Quiet libraries that would flood the feed with HTTP lines.
        for noisy in ("httpx", "httpcore", "urllib3", "watchdog", "fsevents", "asyncio", "PIL", "fpdf",
                      "fontTools", "openai", "uvicorn.access"):
            logging.getLogger(noisy).setLevel(logging.WARNING)

        logging.getLogger("wcr.gui").info("gui started", extra={"frontend": frontend})
        return _feed


def feed() -> ActivityFeed | None:
    return _feed
