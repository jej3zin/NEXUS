"""Optional live smoke test. Uses a temporary database and requires explicit network consent."""
import argparse
import os
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from nexus.main import app


def check(response, status):
    if response.status_code != status:
        raise RuntimeError(f"Unexpected HTTP status {response.status_code}, expected {status}")
    return response.json()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("owner")
    parser.add_argument("repo")
    parser.add_argument("commit")
    parser.add_argument("filename")
    parser.add_argument("--document", choices=["rfc2119", "rfc8174", "pep20"])
    parser.add_argument("--allow-network", action="store_true")
    args = parser.parse_args()
    if not args.allow_network:
        parser.error("Live research requires --allow-network")
    body = {key: getattr(args, key) for key in ("owner", "repo", "commit", "filename")}
    with TemporaryDirectory(prefix="nexus-research-smoke-") as data:
        previous = os.environ.get("XDG_DATA_HOME")
        os.environ["XDG_DATA_HOME"] = data
        try:
            with TestClient(app, base_url="http://127.0.0.1") as client:
                check(client.post("/api/v1/research/evidence", json=dict(body, confirmed=True)), 401)
                client.headers["Authorization"] = "Bearer " + app.state.token
                check(client.post("/api/v1/research/evidence", json=dict(body, confirmed=False)), 403)
                row = check(client.post("/api/v1/research/evidence", json=dict(body, confirmed=True)), 201)
                result = check(client.get(f"/api/v1/research/evidence/{row['id']}/analysis"), 200)
                assert result["report"]["untrusted"] is True
                proposal = check(client.post(f"/api/v1/research/evidence/{row['id']}/propose",
                                             json={"summary": result["draft_summary"]}), 201)
                assert proposal["state"] == "pending"
                assert check(client.get("/api/v1/memories/export"), 200) == []
                if args.document:
                    doc = check(client.post("/api/v1/research/documents",
                                            json={"key": args.document, "confirmed": True}), 201)
                    assert len(doc["digest"]) == 64
                check(client.delete(f"/api/v1/research/evidence/{row['id']}"), 200)
                check(client.get(f"/api/v1/research/evidence/{row['id']}"), 404)
                print("Research live smoke passed; temporary data will be removed.")
        finally:
            if previous is None:
                os.environ.pop("XDG_DATA_HOME", None)
            else:
                os.environ["XDG_DATA_HOME"] = previous


if __name__ == "__main__":
    main()
