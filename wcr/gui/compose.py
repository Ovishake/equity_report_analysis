"""Wire the existing pipeline classes for one GUI run.

Why not `wcr.main.build`: it always uses the Qdrant collection "sentences", and the GUI keeps one
collection per embedding model (FR-021). The constitution allows edits to existing files only to fix
errors, so this second composition point mirrors `build` and adds the collection name. See the
Complexity Tracking table in specs/009-quarterly-report-explainer-gui/plan.md.
"""
from __future__ import annotations

import copy
import logging
import re
from pathlib import Path

from wcr.assess import LlmAssessor
from wcr.audit import AuditLog
from wcr.compare import Comparer
from wcr.embed import Embedder
from wcr.main import Pipeline, load_settings
from wcr.sec import SecFilings
from wcr.store import SentenceStore

from wcr.gui.settings import GuiSettings

log = logging.getLogger(__name__)

DEFAULT_COLLECTION = "sentences"


def collection_for(model: str, default_model: str) -> str:
    """The default embedding model keeps the existing collection, so earlier data is reused."""
    if model == default_model:
        return DEFAULT_COLLECTION
    return DEFAULT_COLLECTION + "__" + re.sub(r"[^a-z0-9]+", "_", model.lower()).strip("_")


def enable_system_certs() -> None:
    """Use the OS certificate store (HTTPS is intercepted on some machines), as `make run` does."""
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception as e:   # optional: missing module or unsupported platform
        log.info("truststore not used", extra={"reason": type(e).__name__})


def pipeline_settings(gui: GuiSettings, llm_model: str, embed_model: str, mode: str,
                      load=load_settings) -> dict:
    """The pipeline's own settings with the GUI's choices on top."""
    settings = copy.deepcopy(load(gui.pipeline_config))
    settings["llm"]["model"] = llm_model
    settings["llm"]["base_url"] = gui.llm_base_url
    settings["embed"]["model"] = embed_model
    settings["qdrant"]["url"] = gui.qdrant_url
    settings["qdrant"]["collection"] = collection_for(embed_model, gui.default_embed)
    settings["sec"]["mode"] = mode
    settings["audit"]["db"] = gui.audit_db
    return settings


def build_pipeline(gui: GuiSettings, llm_model: str, embed_model: str, mode: str) -> Pipeline:
    """Same wiring as `wcr.main.build`, plus the per-model collection."""
    s = pipeline_settings(gui, llm_model, embed_model, mode)
    llm, q = s["llm"], s["qdrant"]
    instructions = Path(llm["prompt_file"]).read_text(encoding="utf-8")

    embedder = Embedder(s["embed"]["model"], cache_dir=s["embed"]["cache_dir"])
    store = SentenceStore(path=q["path"], url=q["url"] or None, dim=embedder.dim, collection=q["collection"])
    comparer = Comparer(embedder, store, match_min=s["compare"]["match_min"], top_k=s["compare"]["top_k"])
    assessor = LlmAssessor(llm["model"], instructions, base_url=llm["base_url"], rewrite_below=llm["rewrite_below"])
    log.info("pipeline built", extra={"llm_model": llm_model, "embed_model": embed_model,
                                      "collection": q["collection"]})
    return Pipeline(SecFilings(lookback=s["sec"]["lookback"]), comparer, assessor,
                    AuditLog(s["audit"]["db"]), llm["model"], llm["prompt_version"])


def needs_new_index(client, collection: str) -> bool:
    """True when this embedding model has no stored vectors yet (its first run will be slower)."""
    if not client.collection_exists(collection):
        return True
    return client.count(collection).count == 0


def index_status(gui: GuiSettings, embed_model: str) -> bool | None:
    """needs_new_index for the configured Qdrant server; None when Qdrant cannot be asked."""
    if not gui.qdrant_url:
        return None
    try:
        from qdrant_client import QdrantClient
        client = QdrantClient(url=gui.qdrant_url, timeout=3)
        try:
            return needs_new_index(client, collection_for(embed_model, gui.default_embed))
        finally:
            client.close()
    except Exception as e:
        log.info("index status unknown", extra={"reason": type(e).__name__})
        return None
