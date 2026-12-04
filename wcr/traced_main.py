"""Run the pipeline with optional Langfuse tracing: `python -m wcr.traced_main AAPL --mode yoy`.

Same arguments and output as `python -m wcr.main`. It reuses `wcr.main.load_settings`, `build`
and `print_report` unchanged. With no Langfuse keys in `.env`, it behaves exactly like `wcr.main`.

Why a second entry point: the constitution (v2.2.0) allows edits to existing files only to fix
errors, so tracing set-up cannot go into `wcr/main.py` yet. See the Complexity Tracking table in
specs/008-llm-observability/plan.md. Once edits are allowed, move these calls into `main.main()`
and delete this module.
"""
import argparse

from dotenv import load_dotenv

from wcr import main as app
from wcr.log import setup_logging
from wcr.tracing import TracedAssessor, Tracing, TracingSettings


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="What changed between two 10-Q filings (traced)")
    parser.add_argument("ticker")
    parser.add_argument("--mode", choices=["yoy", "sequential"])
    parser.add_argument("--config", default="config/default.toml")
    args = parser.parse_args(argv)

    load_dotenv()            # never overrides variables already set in the environment
    setup_logging()
    settings = app.load_settings(args.config)
    pipeline = app.build(settings)

    tracing = Tracing(TracingSettings.from_env())
    tracing.start()
    if tracing.active:
        pipeline.assessor = TracedAssessor(pipeline.assessor, tracing)

    try:
        run_id, results = tracing.run_traced(pipeline, args.ticker.upper(),
                                             args.mode or settings["sec"]["mode"])
        app.print_report(results)
        print(f"\nrun_id: {run_id}  changes: {len(results)}")
    finally:
        tracing.flush()


if __name__ == "__main__":
    main()
