"""Regression for the native smoke's synthetic catalog under thread pressure."""
from http.client import HTTPConnection
import importlib.util
import json
from pathlib import Path
import threading

import pytest


SOURCE = Path(__file__).resolve().parents[2] / "apps/desktop/smoke_catalog.py"
SPEC = importlib.util.spec_from_file_location("smoke_catalog_fixture", SOURCE)
catalog = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(catalog)


def test_catalog_serves_without_per_request_threads(tmp_path, monkeypatch):
    with catalog.synthetic_catalog(tmp_path):
        root = tmp_path / "nexus/foundation"
        llama = json.loads((root / "model-llamacpp-identities.json").read_text())
        localai = json.loads((root / "model-localai-identities.json").read_text())
        assert llama["port"] == localai["port"]
        assert llama["models"] == {"smoke-llama": "a"*64}
        assert localai["models"] == {"smoke-localai": "b"*64}
        with monkeypatch.context() as patch:
            def unexpected_thread(*args, **kwargs):
                pytest.fail("Catalog allocated a new request thread")
            patch.setattr(threading.Thread, "start", unexpected_thread)
            for path, status in [("/v1/models", 200), ("/wrong", 404),
                                 ("/v1/models", 200), ("/v1/models", 200)]:
                connection = HTTPConnection("127.0.0.1", llama["port"], timeout=5)
                try:
                    connection.request("GET", path)
                    response = connection.getresponse()
                    assert response.status == status
                    body = response.read()
                    if status == 200:
                        assert json.loads(body) == {"data": [{"id": "smoke-llama"}, {"id": "smoke-localai"}]}
                finally:
                    connection.close()
