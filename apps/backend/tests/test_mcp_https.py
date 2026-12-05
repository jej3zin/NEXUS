import asyncio
import socket
import ssl
import subprocess
import threading
import time

import httpx
import pytest
import uvicorn
from mcp.server.fastmcp import FastMCP

from nexus.guardian import Policy, RuntimeGuardian
from nexus.integration_transport import ExternalTransport
from nexus.mcp_adapter import MCPAdapter, PROTOCOL_VERSION


def test_mcp_python_sdk_over_https(tmp_path, monkeypatch):
    key = tmp_path / "server.key"
    cert = tmp_path / "server.pem"
    # The sandbox deliberately has a synthetic /etc, without host OpenSSL config.
    config = tmp_path / "openssl.cnf"
    config.write_text("[req]\nprompt = no\ndistinguished_name = dn\n[dn]\nCN = 127.0.0.1\n")
    generated = subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-config", str(config),
            "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
            "-keyout", str(key), "-out", str(cert),
        ],
        capture_output=True,
        check=False,
        timeout=10,
    )
    assert generated.returncode == 0, generated.stderr.decode(errors="replace")
    server = FastMCP("nexus-test", stateless_http=True, json_response=True)

    @server.tool()
    def status() -> str:
        """Return a fixture status."""
        return "ok"

    listener = socket.socket()
    with listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        endpoint = f"https://127.0.0.1:{port}/mcp"
        app_server = uvicorn.Server(uvicorn.Config(
            server.streamable_http_app(),
            ssl_keyfile=str(key),
            ssl_certfile=str(cert),
            log_level="error",
        ))
        thread = threading.Thread(target=app_server.run, kwargs={"sockets": [listener]})
        thread.start()
        try:
            context = ssl.create_default_context(cafile=str(cert))
            with httpx.Client(verify=context, trust_env=False, timeout=1) as probe:
                for _ in range(50):
                    try:
                        assert probe.get(endpoint).status_code in {400, 405, 406}
                        break
                    except httpx.ConnectError:
                        time.sleep(0.1)
                else:
                    pytest.fail("MCP HTTPS server did not start")

            async_client = httpx.AsyncClient

            def local_client(**kwargs):
                return async_client(verify=context, **kwargs)

            monkeypatch.setattr(httpx, "AsyncClient", local_client)
            guardian = RuntimeGuardian(
                tmp_path / "guardian.db",
                Policy(approval_required=frozenset({"network.external"})),
            )
            adapter = MCPAdapter(ExternalTransport(endpoint), allowed_endpoints=frozenset({endpoint}))

            def approve():
                return guardian.approve("network.external", endpoint)

            async def check():
                metadata = await adapter.initialize(guardian, approve(), approve())
                assert metadata["protocolVersion"] == PROTOCOL_VERSION
                assert metadata["serverInfo"]["name"] == "nexus-test"
                result = await adapter.exchange(guardian, approve(), "tools/list", {}, 1)
                assert [tool["name"] for tool in result["tools"]] == ["status"]

            asyncio.run(check())
        finally:
            app_server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive()
