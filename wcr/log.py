import logging
import sys

import structlog


def setup_logging(level: int | str = logging.INFO) -> None:
    """Send stdlib logging (including `extra={...}` fields) to stderr as one JSON object per line.

    stderr keeps stdout free for the report that main.print_report writes.
    """
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=[
            structlog.stdlib.add_log_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.ExtraAdder(),          # lifts extra={...} into the event dict
            structlog.processors.TimeStamper(fmt="iso", utc=True),
        ],
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(default=str),
        ],
    )

    handler = logging.StreamHandler(sys.stderr)   # was sys.stdout
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers[:] = [handler]                  # idempotent: safe to call twice
    root.setLevel(level)
