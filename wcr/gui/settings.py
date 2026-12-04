"""GUI settings: config/gui.toml plus a few environment overrides for containers."""
from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GuiSettings:
    title: str
    subtitle: str
    streamlit_port: int
    nicegui_port: int
    default_llm: str
    default_embed: str
    embed_options: tuple[str, ...]
    runs_db: str
    run_lock: str
    log_dir: str
    audit_db: str
    pipeline_config: str
    ollama_url: str
    qdrant_url: str
    stale_lock_hours: float = 2.0
    activity_lines: int = 200
    default_mode: str = "yoy"

    @property
    def llm_base_url(self) -> str:
        """The OpenAI-compatible endpoint pydantic-ai uses."""
        return self.ollama_url.rstrip("/") + "/v1"

    @classmethod
    def load(cls, path: str = "config/gui.toml", env: Mapping[str, str] | None = None) -> GuiSettings:
        env = os.environ if env is None else env
        with open(path, "rb") as f:
            raw = tomllib.load(f)
        paths = raw["paths"]
        services = raw["services"]
        run = raw.get("run", {})

        runs_db, run_lock, log_dir = paths["runs_db"], paths["run_lock"], paths["log_dir"]
        data_dir = env.get("WCR_GUI_DATA_DIR")
        if data_dir:   # move the GUI's own files, keep their names
            runs_db = str(Path(data_dir) / Path(runs_db).name)
            run_lock = str(Path(data_dir) / Path(run_lock).name)
            log_dir = str(Path(data_dir) / Path(log_dir).name)

        try:   # the pipeline's own default comparison mode
            with open(paths["pipeline_config"], "rb") as f:
                default_mode = tomllib.load(f).get("sec", {}).get("mode", "yoy")
        except OSError:
            default_mode = "yoy"

        return cls(
            title=raw["app"]["title"],
            subtitle=raw["app"]["subtitle"],
            streamlit_port=int(raw["ports"]["streamlit"]),
            nicegui_port=int(raw["ports"]["nicegui"]),
            default_llm=raw["models"]["default_llm"],
            default_embed=raw["models"]["default_embed"],
            embed_options=tuple(raw["models"]["embed_options"]),
            runs_db=runs_db,
            run_lock=run_lock,
            log_dir=log_dir,
            audit_db=paths["audit_db"],
            pipeline_config=paths["pipeline_config"],
            ollama_url=env.get("WCR_OLLAMA_URL") or services["ollama_url"],
            qdrant_url=env.get("WCR_QDRANT_URL", services["qdrant_url"]),
            stale_lock_hours=float(run.get("stale_lock_hours", 2)),
            activity_lines=int(run.get("activity_lines", 200)),
            default_mode=default_mode if default_mode in ("yoy", "sequential") else "yoy",
        )
