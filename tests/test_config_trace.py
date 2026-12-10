import json

import pytest
import yaml

from code2doc.config import Settings
from code2doc.trace import TraceWriter


def test_settings_load(tmp_path):
    config_data = {
        "repos": {
            "backend": "./backend",
            "web": "./web",
            "admin": "./admin",
        },
        "prd": "./PRD.md",
        "llm": {
            "base_url": "http://localhost:8000",
            "api_key_env": "TEST_KEY",
        },
    }
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.dump(config_data))

    settings = Settings.load(config_path)
    assert settings.repos.backend == "./backend"
    assert settings.llm.base_url == "http://localhost:8000"
    assert settings.llm.api_key_env == "TEST_KEY"
    assert settings.gates.max_rewrite_rounds == 3


def test_settings_defaults():
    settings = Settings()
    assert settings.repos.backend == "./yuwell-breathcare-management"
    assert settings.llm.models.strong == "qwen-max"
    assert settings.concurrency.research_workers == 2


def test_settings_missing_api_key(monkeypatch):
    settings = Settings()
    monkeypatch.delenv("CODE2DOC_LLM_KEY", raising=False)
    with pytest.raises(ValueError, match="CODE2DOC_LLM_KEY"):
        settings.llm.get_api_key()


def test_settings_api_key_present(monkeypatch):
    settings = Settings()
    monkeypatch.setenv("CODE2DOC_LLM_KEY", "test-key-123")
    assert settings.llm.get_api_key() == "test-key-123"


def test_trace_writer(tmp_path):
    session_dir = tmp_path / "session"
    with TraceWriter(session_dir) as tw:
        tw.phase_enter("baseline")
        tw.tool_call("git-recon", exit_code=0, duration_s=1.5)
        tw.llm_call(
            model="qwen-plus",
            tokens_in=1000,
            tokens_out=500,
            latency_s=2.3,
            retry=0,
        )
        tw.gate("GATE1", decision="approve", note="looks good")
        tw.degrade(reason="test_env missing")
        tw.phase_exit("baseline", status="ok")

    trace_path = session_dir / "trace.jsonl"
    assert trace_path.exists()

    lines = trace_path.read_text().strip().split("\n")
    assert len(lines) == 6

    events = [json.loads(line) for line in lines]
    assert events[0]["event"] == "phase_enter"
    assert events[0]["phase"] == "baseline"
    assert events[1]["event"] == "tool_call"
    assert events[1]["tool"] == "git-recon"
    assert events[2]["event"] == "llm_call"
    assert events[2]["tokens_in"] == 1000
    assert events[3]["event"] == "gate"
    assert events[3]["decision"] == "approve"
    assert events[4]["event"] == "degrade"
    assert events[5]["event"] == "phase_exit"


def test_trace_writer_requires_context(tmp_path):
    tw = TraceWriter(tmp_path / "session")
    with pytest.raises(RuntimeError, match="not in context"):
        tw.phase_enter("test")
