import json
import logging
from time import monotonic

from nexus.ollama_metrics import record


def test_metrics_do_not_publish_content(caplog):
    with caplog.at_level(logging.INFO,logger="nexus.ollama_metrics"):
        record("agent","response",monotonic(),step=2,output_budget=512,envelope={
            "load_duration":123,"eval_count":42,"prompt_eval_count":55,
            "done_reason":"length","model":"private-model","prompt":"private prompt",
            "message":{"content":"private response","thinking":"private reasoning",
                       "tool_calls":[{"arguments":"private arguments"}]},
        })
    data=json.loads(caplog.records[-1].getMessage().split(" ",1)[1])
    assert data["load_duration"]==123 and data["eval_count"]==42
    assert data["done_reason"]=="length" and data["tool_count"]==1
    assert data["thinking_chars"]==17 and data["content_chars"]==16
    assert "private" not in caplog.text


def test_invalid_metrics_are_not_reported(caplog):
    with caplog.at_level(logging.INFO,logger="nexus.ollama_metrics"):
        record("generate","response",monotonic(),envelope={"done_reason":"secret",
            "eval_count":True,"load_duration":-1,"eval_duration":10**16})
    data=json.loads(caplog.records[-1].getMessage().split(" ",1)[1])
    assert data["done_reason"]=="unknown"
    assert not {"eval_count","load_duration","eval_duration"}.intersection(data)
    assert "secret" not in caplog.text
