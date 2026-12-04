import logging
import threading

from wcr.gui.tokens import TokenCounter, TokenUsage


def _log(name, msg, **extra):
    logging.getLogger(name).info(msg, extra=extra)


def test_counts_assessed_records_and_run_id():
    counter = TokenCounter().attach()
    try:
        _log("wcr.main", "run started", run_id="abc123", ticker="T", mode="yoy")
        _log("wcr.assess", "assessed", candidate_id="c1", input_tokens=10, output_tokens=5)
        _log("wcr.assess", "assessed", candidate_id="c2", input_tokens=7, output_tokens=3)
        _log("wcr.assess", "assessing", candidate_id="c3", old_len=1, new_len=2)   # ignored
        _log("wcr.compare", "assessed", input_tokens=999, output_tokens=999)       # other logger: ignored
    finally:
        counter.detach()
    assert counter.run_id == "abc123"
    assert counter.usage() == TokenUsage(17, 8)
    assert counter.usage().total == 25
    assert counter.calls == 2


def test_missing_values_and_reset():
    counter = TokenCounter().attach()
    try:
        _log("wcr.assess", "assessed", input_tokens=None, output_tokens=None)
    finally:
        counter.detach()
    assert counter.usage() == TokenUsage(0, 0)
    counter.reset()
    assert counter.run_id is None and counter.calls == 0


def test_only_counts_its_own_thread():
    counter = TokenCounter(thread_id=threading.get_ident()).attach()
    try:
        t = threading.Thread(target=_log, args=("wcr.assess", "assessed"),
                             kwargs={"input_tokens": 50, "output_tokens": 50})
        t.start()
        t.join()
        _log("wcr.assess", "assessed", input_tokens=1, output_tokens=2)
    finally:
        counter.detach()
    assert counter.usage() == TokenUsage(1, 2)
