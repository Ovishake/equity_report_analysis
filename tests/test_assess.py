from types import SimpleNamespace

import pytest
from pydantic_ai import ModelRetry
from pydantic_ai.models.test import TestModel

from wcr.assess import LlmAssessor
from wcr.models import Assessment, Candidate

OLD = "We may face supply delays in Asia."
NEW = "We will face supply delays in Asia."


# ---------- helpers ----------

def cand(**changes) -> Candidate:
    base = dict(id="c1", section="risk_factors", old=OLD, new=NEW,
                similarity=0.98, unchanged=False, signal_changed=True)
    return Candidate(**(base | changes))


def answer(evidence=(), abstain=False) -> Assessment:
    return Assessment(change_type="other", direction="more_negative",
                      evidence=evidence, rationale="x", abstain=abstain)


def check(evidence=(), abstain=False) -> Assessment:
    ctx = SimpleNamespace(deps=cand())   # check_evidence only reads ctx.deps
    return LlmAssessor.check_evidence(ctx, answer(evidence, abstain))


def assess_with_fake_llm(llm_answer: dict, c: Candidate) -> Assessment:
    """Run the real assessor, but a fake model gives the answer. No Ollama needed."""
    assessor = LlmAssessor("qwen2.5:3b", instructions="test")
    with assessor.agent.override(model=TestModel(custom_output_args=llm_answer)):
        return assessor.assess(c)


# ---------- guardrail ----------

def test_exact_phrase_passes():
    assert check(("will face supply delays",))


def test_phrase_ignores_case_and_spaces():
    assert check(("WILL  face\nsupply",))


def test_invented_phrase_is_rejected():
    with pytest.raises(ModelRetry):
        check(("will cut guidance",))


def test_too_short_phrase_is_rejected():
    with pytest.raises(ModelRetry):
        check(("will",))


def test_no_evidence_is_rejected_unless_abstain():
    with pytest.raises(ModelRetry):
        check()
    assert check(abstain=True).abstain


# ---------- assess ----------

def test_good_answer_is_returned():
    a = assess_with_fake_llm({"change_type": "risk_added", "direction": "more_negative",
                              "evidence": ["will face supply delays"], "rationale": "may to will"}, cand())
    assert a.change_type == "risk_added"
    assert not a.abstain


def test_invented_evidence_every_time_becomes_abstain():
    a = assess_with_fake_llm({"change_type": "risk_added", "direction": "more_negative",
                              "evidence": ["the company is bankrupt"], "rationale": "x"}, cand())
    assert a.abstain


def test_rewrite_skips_llm():
    a = LlmAssessor("qwen2.5:3b", instructions="test").assess(cand(similarity=0.3))
    assert a.abstain
    assert "rewrite" in a.rationale