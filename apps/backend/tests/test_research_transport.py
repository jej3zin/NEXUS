import asyncio
import httpx
import pytest
from nexus.guardian import RuntimeGuardian, Policy
from nexus.integration_transport import ExternalTransport
from nexus.research import DOCUMENTS


class Stream(httpx.AsyncByteStream):
    def __init__(self, body):
        self.body = body

    async def __aiter__(self):
        yield self.body


@pytest.mark.parametrize("status,headers,body,error", [
    (200, {"content-type":"text/plain; charset=utf-8"}, b"document", None),
    (200, {"content-type":"text/html"}, b"<p>document</p>", None),
    (200, {"content-type":"application/octet-stream"}, b"binary", ValueError),
    (200, {"content-type":"text/plain","content-encoding":"gzip"}, b"compressed", ValueError),
    (302, {"location":"https://example.org/redirect"}, b"", httpx.HTTPStatusError),
    (200, {"content-type":"text/plain"}, b"x"*65537, ValueError),
])
def test_document_transport(tmp_path, monkeypatch, status, headers, body, error):
    path = tmp_path / "guardian.db"
    guardian = RuntimeGuardian(path, Policy(approval_required=frozenset({"network.external"})))
    endpoint = DOCUMENTS["rfc2119"][0]
    calls = []
    original = httpx.AsyncClient

    def handler(request):
        calls.append(request)
        assert str(request.url) == endpoint
        assert request.method == "GET"
        assert "authorization" not in request.headers
        assert request.headers["accept"] == "text/plain, text/html"
        return httpx.Response(status, headers=headers, stream=Stream(body))

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))
    transport = ExternalTransport(endpoint)
    approval = guardian.approve("network.external", endpoint)
    if error is None:
        assert asyncio.run(transport.request(guardian, approval, text_response=True)) == body
    else:
        with pytest.raises(error):
            asyncio.run(transport.request(guardian, approval, text_response=True))
    assert len(calls) == 1
    with pytest.raises(PermissionError):
        asyncio.run(transport.request(guardian, approval, text_response=True))


def test_document_transport_refuses_credentials_or_post(tmp_path, monkeypatch):
    guardian = RuntimeGuardian(tmp_path / "guardian.db", Policy(approval_required=frozenset({"network.external"})))
    endpoint = DOCUMENTS["rfc2119"][0]
    def forbidden(**kwargs):
        raise AssertionError("Unexpected transport initialization")
    monkeypatch.setattr(httpx, "AsyncClient", forbidden)
    for transport, payload in [(ExternalTransport(endpoint, "token"), None), (ExternalTransport(endpoint), {})]:
        approval = guardian.approve("network.external", endpoint)
        with pytest.raises(ValueError):
            asyncio.run(transport.request(guardian, approval, payload, text_response=True))
