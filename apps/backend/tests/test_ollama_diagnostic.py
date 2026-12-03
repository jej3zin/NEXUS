import asyncio
import json

import httpx
import pytest

from nexus import ollama_diagnostic as diagnostic


def test_active_sample_filters_other_models_and_invalid_metrics():
    value={"models":[{"name":"local","digest":"a"*64,"size":200,"size_vram":100,"context_length":4096},
                     {"name":"private","digest":"b"*64,"size":400},
                     {"name":"local","digest":"a"*64,"size":True,"size_vram":-1}]}
    result=diagnostic.active_sample(value,"local","a"*64)
    assert result=={"target":[{"size":200,"size_vram":100,"context_length":4096},{}],"other_models":1}
    assert "private" not in json.dumps(result)


@pytest.mark.parametrize("label,message,reason,expected",[
    ("direct",{"content":"4"},"stop",True),
    ("direct",{"content":"4, because..."},"stop",False),
    ("direct",{"content":"4"},"length",False),
    ("direct",{"thinking":"4"},"stop",False),
    ("tool_request",{"tool_calls":[{"function":{"name":"memory_search","arguments":{"query":"NEXUS"}}}]},"stop",True),
    ("tool_request",{"tool_calls":[{"function":{"name":"memory_search","arguments":{"query":"different"}}}]},"stop",False),
    ("synthesis",{"content":"offline"},"stop",True),
    ("synthesis",{"content":"offline","tool_calls":[{}]},"stop",False),
])
def test_outcome_distinguishes_quality_and_transport(label,message,reason,expected):
    value={"model":"local","done":True,"done_reason":reason,"message":message,"eval_count":42}
    report=diagnostic.outcome(label,value,"local")
    assert report["pass"] is expected
    assert report["eval_count"]==42
    assert "content" not in report and "thinking" not in report


def test_bounded_probe_uses_only_synthetic_input_and_no_dispatch(monkeypatch):
    requests=[]
    async def handler(request):
        requests.append(request.url.path)
        if request.url.path=="/api/ps":
            return httpx.Response(200,json={"models":[]})
        assert request.url.path=="/api/chat"
        body=json.loads(request.content)
        assert body["think"] is False and body["keep_alive"]==0
        assert body["options"]=={"num_ctx":4096,"num_predict":512,"num_thread":2,"temperature":0}
        assert body["tools"]==[]
        await asyncio.sleep(0.05)
        return httpx.Response(200,json={"model":"local","done":True,"done_reason":"stop","message":{"content":"4"}})
    monkeypatch.setattr(diagnostic,"gpu_snapshot",lambda:[])
    async def scenario():
        async with httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)) as c:
            report=await diagnostic.probe(c,"local","a"*64,"direct")
            assert report["pass"] and report["samples"] and report["peak_attested"] is False
            with pytest.raises(ValueError,match="endpoint denied"):
                await diagnostic.bounded(c,"POST","/api/pull")
    asyncio.run(scenario())
    assert requests.count("/api/chat")==1 and "/api/ps" in requests


def test_diagnostic_rejects_mismatched_response():
    with pytest.raises(ValueError,match="mismatched"):
        diagnostic.outcome("direct",{"done":True,"model":"other"},"local")
