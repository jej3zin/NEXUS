import subprocess

import pytest

from nexus.model_router_live_check import checked_head


def test_pinned_clean_worktree(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args], text=True).strip()

    git("init", "-q")
    path = tmp_path / "source.py"
    path.write_text("value = 1\n")
    git("add", "source.py")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-qm", "test")
    sha = git("rev-parse", "HEAD")
    assert checked_head(tmp_path, sha) == sha
    wrong = "0" * 40 if sha != "0" * 40 else "1" * 40
    with pytest.raises(RuntimeError, match="Expected clean pinned commit"):
        checked_head(tmp_path, wrong)
    (tmp_path / "local.log").write_text("test log")
    assert checked_head(tmp_path, sha) == sha
    path.write_text("value = 2\n")
    with pytest.raises(RuntimeError, match="Expected clean pinned commit"):
        checked_head(tmp_path, sha)
    git("add", "source.py")
    with pytest.raises(RuntimeError, match="Expected clean pinned commit"):
        checked_head(tmp_path, sha)


def test_benchmark_pinned_identity_and_no_fallback():
    import httpx
    import json
    from nexus.model_router_benchmark import benchmark
    requests=[]
    def handler(request):
        requests.append(request)
        assert request.url.host=="127.0.0.1"
        assert request.url.params["provider"]=="ollama"
        body=json.loads(request.content)
        assert body["confirmed"] is True and body["max_attempts"]==1
        assert body["name"]=="test" and body["digest"]=="a"*64
        return httpx.Response(200,json={"identity":"test@"+"a"*64,"provider":"ollama","text":"4","elapsed_ms":10,"system_resources":{"peak_measured":False}})
    with httpx.Client(base_url="http://127.0.0.1:8765",transport=httpx.MockTransport(handler)) as client:
        result=benchmark(client,"ollama",[{"prompt":"2+2","expected":"4"}],"test","a"*64,2048,32)
    assert len(requests)==1
    assert result["exact_match_rate"]==1 and result["peak_measured"] is False


def test_benchmark_rejects_duplicate_dataset_keys(tmp_path):
    from nexus.model_router_benchmark import load_cases
    path=tmp_path/"cases.json"
    path.write_text('[{"prompt":"one","prompt":"two","expected":"x"}]')
    with pytest.raises(ValueError,match="Duplicate JSON key"):
        load_cases(path)


def test_benchmark_rejects_unexpected_identity():
    import httpx
    from nexus.model_router_benchmark import benchmark
    with httpx.Client(base_url="http://127.0.0.1:8765",transport=httpx.MockTransport(lambda _:httpx.Response(200,json={"identity":"other@"+"a"*64,"provider":"ollama"}))) as client:
        with pytest.raises(ValueError,match="Unexpected benchmark identity"):
            benchmark(client,"ollama",[{"prompt":"2+2","expected":"4"}],"test","a"*64,2048,32)


@pytest.mark.parametrize("detail,code",[
    ({"code":"output_budget_exhausted"},"output_budget_exhausted"),
    ({"code":"private provider text"},"unspecified"),
    ("private provider text","unspecified"),
])
def test_benchmark_reports_only_safe_diagnostic(detail,code):
    import httpx
    from nexus.model_router_benchmark import benchmark
    with httpx.Client(base_url="http://127.0.0.1:8765",transport=httpx.MockTransport(lambda _:httpx.Response(422,json={"detail":detail}))) as client:
        with pytest.raises(RuntimeError,match=f"Benchmark case 1: HTTP 422, reason={code}") as error:
            benchmark(client,"ollama",[{"prompt":"2+2","expected":"4"}],"test","a"*64,2048,32)
        assert "private provider text" not in str(error.value)


@pytest.mark.parametrize("rate", [0.0, 2/3, None, True, "1"])
def test_live_benchmark_gate_rejects_nonperfect_or_invalid_rate(rate):
    from nexus.model_router_live_check import require_benchmark_quality
    with pytest.raises(ValueError,match="quality gate failed"):
        require_benchmark_quality({"exact_match_rate":rate})


def test_live_benchmark_gate_accepts_perfect_rate():
    from nexus.model_router_live_check import require_benchmark_quality
    require_benchmark_quality({"exact_match_rate":1.0})
