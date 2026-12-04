"""Small client for the Ollama endpoints the GUI needs: list, loaded state, unload."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

log = logging.getLogger(__name__)


class ServiceUnavailable(Exception):
    """Ollama (or another local service) cannot be reached."""


@dataclass(frozen=True)
class LoadedModel:
    name: str
    size: int          # bytes in memory
    size_vram: int     # bytes of that on the GPU

    @property
    def on_gpu(self) -> bool:
        return self.size_vram > 0


class OllamaClient:
    """Usage:
        ollama = OllamaClient("http://localhost:11434")
        ollama.list_models()   # ["qwen2.5:3b", ...]
        ollama.loaded()        # [LoadedModel("qwen2.5:3b", ..., size_vram=...)]
        ollama.unload("qwen2.5:3b")
    """

    def __init__(self, base_url: str, http: httpx.Client | None = None, timeout: float = 5.0):
        self.base_url = base_url.rstrip("/")
        self.http = http or httpx.Client(base_url=self.base_url, timeout=timeout)

    def _get(self, path: str) -> dict:
        try:
            r = self.http.get(path)
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as e:
            log.warning("ollama unavailable", extra={"reason": type(e).__name__})
            raise ServiceUnavailable("Model service unavailable. Start Ollama and retry.") from e

    def list_models(self) -> list[str]:
        """Installed chat models, sorted. Embedding-only models are left out."""
        models = self._get("/api/tags").get("models", [])
        names = sorted(m["name"] for m in models if "embed" not in m["name"].lower())
        log.info("models listed", extra={"count": len(names)})
        return names

    def loaded(self) -> list[LoadedModel]:
        models = self._get("/api/ps").get("models", [])
        return [LoadedModel(m["name"], int(m.get("size", 0)), int(m.get("size_vram", 0))) for m in models]

    def unload(self, model: str) -> None:
        """keep_alive=0 asks Ollama to drop the model from RAM and VRAM now (same as `ollama stop`)."""
        try:
            r = self.http.post("/api/generate", json={"model": model, "keep_alive": 0}, timeout=30)
            if r.status_code == 404:   # not installed: nothing to unload
                return
            r.raise_for_status()
        except httpx.HTTPError as e:
            log.warning("ollama unload failed", extra={"model": model, "reason": type(e).__name__})
            raise ServiceUnavailable("Model service unavailable. Start Ollama and retry.") from e
        log.info("model unloaded", extra={"model": model})
