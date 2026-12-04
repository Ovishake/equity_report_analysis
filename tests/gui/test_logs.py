import logging

from wcr.gui.logs import ActivityFeed


def test_feed_keeps_last_lines_with_ids_and_counts_only():
    feed = ActivityFeed(maxlen=3)
    log = logging.getLogger("wcr.gui.test_feed")
    log.setLevel(logging.INFO)
    log.addHandler(feed)
    try:
        for i in range(5):
            log.info("step", extra={"run_id": f"r{i}", "done": i, "secret_text": "do not show"})
    finally:
        log.removeHandler(feed)
    lines = feed.lines()
    assert len(lines) == 3
    assert "run_id=r4" in lines[-1] and "done=4" in lines[-1]
    assert "secret_text" not in lines[-1]          # only whitelisted fields
    assert feed.text().splitlines()[0] == lines[-1]  # newest first
    assert feed.version == 5
