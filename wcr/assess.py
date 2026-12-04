import logging

from pydantic_ai import Agent, ModelRetry, RunContext, UnexpectedModelBehavior
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.ollama import OllamaProvider

from wcr.models import Assessment, Candidate

log = logging.getLogger(__name__)


class LlmAssessor:
    """Ask a local LLM what one changed sentence means.

    Usage:
        assessor = LlmAssessor("qwen2.5:3b", instructions=open("config/prompt_assess.txt").read())
        assessment = assessor.assess(candidate)
    """

    MIN_EVIDENCE_WORDS = 3   # "will" alone proves nothing, so evidence needs 3+ words

    def __init__(self, model: str, instructions: str,
                 base_url: str = "http://localhost:11434/v1", rewrite_below: float = 0.5):
        self.rewrite_below = rewrite_below   # below this similarity, OLD and NEW are a rewrite

        llm = OpenAIChatModel(model, provider=OllamaProvider(base_url=base_url))
        self.agent = Agent(
            llm,
            deps_type=Candidate,          # the guardrail needs OLD and NEW text
            output_type=Assessment,       # the LLM must return this typed object
            instructions=instructions,
            retries=2,                    # 2 more tries if the guardrail rejects the answer
            model_settings={"temperature": 0.0},
        )
        self.agent.output_validator(self.check_evidence)

    def assess(self, c: Candidate) -> Assessment:
        """Return the LLM's assessment, or an abstain if it cannot give a checked answer."""
        # 1. A rewrite is too different to compare sentence by sentence.
        if c.old and c.new and c.similarity < self.rewrite_below:
            log.info("rewrite, skip llm", extra={"candidate_id": c.id, "similarity": c.similarity})
            return self.abstain("rewrite: old and new are too different to compare")

        # 2. Ask the LLM. The guardrail runs on each answer.
        try:
            # to see which candidate the LLM is assessing, we log the lengths of the old and new sentences
            log.info("assessing", extra={"candidate_id": c.id, "old_len": len(c.old or ""), "new_len": len(c.new or "")})
            result = self.agent.run_sync(self.build_prompt(c), deps=c)
        except UnexpectedModelBehavior:
            # The guardrail rejected every answer, so a human must decide.
            log.warning("llm abstain", extra={"candidate_id": c.id})
            return self.abstain("model output failed validation after retries")

        log.info("assessed", extra={
            "candidate_id": c.id,
            "change_type": result.output.change_type,
            "abstain": result.output.abstain,
            "input_tokens": result.usage.input_tokens,
            "output_tokens": result.usage.output_tokens,
        })
        return result.output

    @staticmethod
    def build_prompt(c: Candidate) -> str:
        return (
            f"SECTION: {c.section}\n"
            f"FLAGS: numbers_changed={c.numbers_changed}, signal_changed={c.signal_changed}\n"
            f"OLD: {c.old or '(none: the sentence is new)'}\n"
            f"NEW: {c.new or '(none: the sentence was removed)'}"
        )

    @classmethod
    def check_evidence(cls, ctx: RunContext[Candidate], out: Assessment) -> Assessment:
        """Guardrail: every evidence phrase must be copied from OLD or NEW."""
        if out.abstain:
            return out
        if not out.evidence:
            raise ModelRetry("Give at least one evidence phrase, or set abstain to true.")

        source = cls.squash(f"{ctx.deps.old or ''}\n{ctx.deps.new or ''}")
        too_short = [e for e in out.evidence if len(e.split()) < cls.MIN_EVIDENCE_WORDS]
        not_found = [e for e in out.evidence if cls.squash(e) not in source]

        if too_short or not_found:
            # This message goes back to the LLM, so it can fix its answer.
            raise ModelRetry(
                f"Evidence must be exact phrases of {cls.MIN_EVIDENCE_WORDS}+ words copied from OLD or NEW. "
                f"Too short: {too_short}. Not found: {not_found}."
            )
        return out

    @staticmethod
    def abstain(reason: str) -> Assessment:
        return Assessment(change_type="other", direction="neutral", rationale=reason, abstain=True)

    @staticmethod
    def squash(text: str) -> str:
        """Ignore spaces and letter case when comparing text."""
        return " ".join(text.split()).casefold()