import argparse
import logging
import tomllib
import uuid
from pathlib import Path

from wcr.assess import LlmAssessor
from wcr.audit import AuditLog
from wcr.compare import Comparer
from wcr.embed import Embedder
from wcr.log import setup_logging
from wcr.models import Assessment, Candidate
from wcr.sec import SecFilings
from wcr.store import SentenceStore

log = logging.getLogger(__name__)


def load_settings(path: str = "config/default.toml") -> dict:
    """Read the TOML defaults, then let the Metaflow bake-off winner override the LLM choice."""
    with open(path, "rb") as f:
        settings = tomllib.load(f)
    try:
        from metaflow import Flow   # optional: Metaflow may not run on native Windows
        winner = Flow("BakeoffFlow").latest_successful_run.data.winner
        settings["llm"].update(model=winner["model"], prompt_version=winner["prompt_version"])
        log.info("using bake-off winner", extra=winner)
    except Exception as e:
        log.info("using default llm settings", extra={"reason": type(e).__name__})
    return settings


class Pipeline:
    """sec -> compare -> assess -> audit, for one ticker."""

    def __init__(self, sec, comparer: Comparer, assessor: LlmAssessor, audit: AuditLog,
                 model: str, prompt_version: str):
        self.sec = sec
        self.comparer = comparer
        self.assessor = assessor
        self.audit = audit
        self.model = model
        self.prompt_version = prompt_version

    def run(self, ticker: str, mode: str = "yoy") -> tuple[str, list[tuple[Candidate, Assessment]]]:
        run_id = uuid.uuid4().hex[:12]
        log.info("run started", extra={"run_id": run_id, "ticker": ticker, "mode": mode})

        new, old = self.sec.latest_pair(ticker, mode)
        candidates = self.comparer.compare(new, old)
        # The embedder and the LLM do not fit in RAM together on a small machine: free one first.
        release = getattr(self.comparer.embedder, "release", None)
        if release:
            release()

        results = []
        for c in candidates:
            a = self.assessor.assess(c)
            self.audit.record_assessment(run_id, ticker, new.ref.accession_no, old.ref.accession_no,
                                         c, a, self.model, self.prompt_version)
            results.append((c, a))

        log.info("run finished", extra={"run_id": run_id, "changes": len(results),
                                        "abstained": sum(a.abstain for _, a in results)})
        return run_id, results


def build(settings: dict) -> Pipeline:
    """Create every real object from the settings. Tests build a Pipeline with fakes instead."""
    llm = settings["llm"]
    q = settings["qdrant"]
    instructions = Path(llm["prompt_file"]).read_text(encoding="utf-8")

    embedder = Embedder(settings["embed"]["model"], cache_dir=settings["embed"]["cache_dir"])
    store = SentenceStore(path=q["path"], url=q["url"] or None, dim=embedder.dim)   # dim from the model
    comparer = Comparer(embedder, store, match_min=settings["compare"]["match_min"],
                        top_k=settings["compare"]["top_k"])
    assessor = LlmAssessor(llm["model"], instructions, base_url=llm["base_url"],
                           rewrite_below=llm["rewrite_below"])

    return Pipeline(SecFilings(lookback=settings["sec"]["lookback"]), comparer, assessor,
                    AuditLog(settings["audit"]["db"]), llm["model"], llm["prompt_version"])


def print_report(results: list[tuple[Candidate, Assessment]]) -> None:
    for c, a in results:
        label = "ABSTAIN" if a.abstain else f"{a.change_type} / {a.direction}"
        print(f"\n[{c.section}] {label}")
        print(f"  OLD: {c.old or '-'}")
        print(f"  NEW: {c.new or '-'}")
        if not a.abstain:
            print(f"  WHY: {a.rationale}")


def main() -> None:
    parser = argparse.ArgumentParser(description="What changed between two 10-Q filings")
    parser.add_argument("ticker")
    parser.add_argument("--mode", choices=["yoy", "sequential"])
    parser.add_argument("--config", default="config/default.toml")
    args = parser.parse_args()

    setup_logging()
    settings = load_settings(args.config)
    pipeline = build(settings)
    run_id, results = pipeline.run(args.ticker.upper(), args.mode or settings["sec"]["mode"])
    print_report(results)
    print(f"\nrun_id: {run_id}  changes: {len(results)}")


if __name__ == "__main__":
    main()