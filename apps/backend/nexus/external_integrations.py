"""External execution is restricted to administrator-configured endpoints."""
import os
from urllib.parse import urlsplit
from nexus.integration_transport import ExternalTransport
from nexus.integration_credentials import read_token

def configured_transport(root, item):
    if item != "github-public":
        raise PermissionError("Unknown external integration")
    # Fixed public endpoint; no user-controlled host, path or query.
    token = None
    if os.environ.get("NEXUS_GITHUB_AUTH") == "1":
        token = read_token(root, item)
    return ExternalTransport("https://api.github.com", token)

async def github_read(root, guardian, approval):
    return await configured_transport(root,"github-public").request(guardian,approval)
