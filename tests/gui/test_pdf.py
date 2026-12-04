import re

from wcr.gui.pdf import render_pdf, safe
from wcr.gui.runs import RunSnapshot
from wcr.models import Assessment, Candidate

C = Candidate(id="c", section="risk_factors", old="We may face delays.", new="We will face delays.",
              similarity=0.9, unchanged=False)
A = Assessment(change_type="risk_added", direction="more_negative", evidence=("will face delays",),
               rationale="may became will")
ABSTAIN = Assessment(change_type="other", direction="neutral", rationale="unsure", abstain=True)


def run(findings, mode="yoy", tokens=(100, 20), source="snapshot"):
    return RunSnapshot("run-9", "2026-12-03T10:00:00+00:00", "2026-12-03T10:05:00+00:00", "AAPL", mode,
                       "qwen2.5:3b", "snowflake/snowflake-arctic-embed-xs" if mode else None, "v1",
                       "new-1", "old-1", "completed", *tokens, findings=tuple(findings), source=source)


def page_count(data: bytes) -> int:
    return int(re.search(rb"/Count (\d+)", data).group(1))


def test_pdf_has_title_details_and_every_finding():
    data = render_pdf(run([(C, A), (C, ABSTAIN)]), compress=False)
    assert data.startswith(b"%PDF")
    for s in (b"Quarterly Report Explainer", b"AAPL", b"same quarter last year", b"qwen2.5:3b",
              b"snowflake/snowflake-arctic-embed-xs", b"100 / 20 / 120", b"Risk added", b"Abstained",
              b"will face delays", b"unsure"):
        assert s in data, s


def test_audit_only_run_says_not_recorded():
    data = render_pdf(run([(C, A)], mode=None, tokens=(None, None), source="audit"), compress=False)
    assert b"not recorded" in data


def test_unicode_is_made_safe():
    assert safe("“quoted” — dash \U0001F600") == '"quoted" - dash ?'
    c = Candidate(id="u", section="mdna", old=None, new="Sales rose — “strongly” 中",
                  similarity=0, unchanged=False)
    render_pdf(run([(c, A)]))   # must not raise


def test_many_findings_paginate():
    assert page_count(render_pdf(run([(C, A)] * 40), compress=False)) > 1
