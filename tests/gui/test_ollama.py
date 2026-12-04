import json

import httpx
import pytest

from wcr.gui.ollama import LoadedModel, OllamaClient, ServiceUnavailable


def client(handler) -> OllamaClient:
    return OllamaClient("http://ollama", http=httpx.Client(base_url="http://ollama",
                                                          transport=httpx.MockTransport(handler)))


def test_list_models_sorted_without_embedders():
    def handler(req):
        assert req.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": "qwen2.5:7b"}, {"name": "nomic-embed-text:latest"},
                                                    {"name": "qwen2.5:3b"}]})
    assert client(handler).list_models() == ["qwen2.5:3b", "qwen2.5:7b"]


def test_loaded_parses_vram():
    def handler(req):
        assert req.url.path == "/api/ps"
        return httpx.Response(200, json={"models": [{"name": "qwen2.5:3b", "size": 3000, "size_vram": 2500}]})
    loaded = client(handler).loaded()
    assert loaded == [LoadedModel("qwen2.5:3b", 3000, 2500)] and loaded[0].on_gpu


def test_unload_sends_keep_alive_zero():
    seen = {}

    def handler(req):
        seen["path"] = req.url.path
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"done": True})
    client(handler).unload("qwen2.5:3b")
    assert seen == {"path": "/api/generate", "body": {"model": "qwen2.5:3b", "keep_alive": 0}}


def test_unload_of_unknown_model_is_quiet():
    client(lambda req: httpx.Response(404, json={"error": "not found"})).unload("nope")


def test_connection_errors_become_service_unavailable():
    def handler(req):
        raise httpx.ConnectError("refused")
    c = client(handler)
    with pytest.raises(ServiceUnavailable):
        c.list_models()
    with pytest.raises(ServiceUnavailable):
        c.loaded()
    with pytest.raises(ServiceUnavailable):
        c.unload("qwen2.5:3b")
