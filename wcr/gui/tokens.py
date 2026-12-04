"""Count LLM tokens of one run from the log records the pipeline already writes.

`LlmAssessor` logs "assessed" with input_tokens / output_tokens, and `Pipeline.run` logs "run started"
with run_id. This handler reads only those IDs and counts (Principle VIII), so no pipeline code changes.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens


class TokenCounter(logging.Handler):
    """Usage:
        counter = TokenCounter(thread_id=threading.get_ident())
        counter.attach()
        ... run the pipeline ...
        counter.usage(), counter.run_id
        counter.detach()
    """

    def __init__(self, thread_id: int | None = None, logger_name: str = "wcr"):
        super().__init__(level=logging.INFO)
        self.thread_id = thread_id      # only count records from this thread (the run's worker)
        self.logger_name = logger_name
        self._lock = threading.Lock()
        self._input = 0
        self._output = 0
        self._calls = 0
        self.run_id: str | None = None

    def emit(self, record: logging.LogRecord) -> None:
        if self.thread_id is not None and record.thread != self.thread_id:
            return
        msg = record.getMessage()
        if record.name == "wcr.main" and msg == "run started":
            with self._lock:
                self.run_id = getattr(record, "run_id", None)
        elif record.name == "wcr.assess" and msg == "assessed":
            with self._lock:
                self._input += int(getattr(record, "input_tokens", 0) or 0)
                self._output += int(getattr(record, "output_tokens", 0) or 0)
                self._calls += 1

    def attach(self) -> TokenCounter:
        logger = logging.getLogger(self.logger_name)
        # INFO records must be created for the handler to see them, even if logging was not set up.
        if logger.getEffectiveLevel() > logging.INFO:
            logger.setLevel(logging.INFO)
        logger.addHandler(self)
        return self

    def detach(self) -> None:
        logging.getLogger(self.logger_name).removeHandler(self)

    def reset(self) -> None:
        with self._lock:
            self._input = self._output = self._calls = 0
            self.run_id = None

    def usage(self) -> TokenUsage:
        with self._lock:
            return TokenUsage(self._input, self._output)

    @property
    def calls(self) -> int:
        return self._calls
