import httpx
from app.config import Env
from app.llm import Gemini, AIUnavailable
from app.store import MemoryStore
import pytest

ENV = Env.load({"GEMINI_API_KEY": "k", "GEMINI_MODEL": "main", "GEMINI_FALLBACK_MODEL": "lite"})


def client(fail_main=True):
    def h(req):
        if "models/main:" in str(req.url) and fail_main:
            return httpx.Response(503)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"decisions": []}'}]}}],
                                         "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "thoughtsTokenCount": 3}})
    return httpx.Client(transport=httpx.MockTransport(h))


def test_falls_back_to_lite_model_and_logs_both_attempts():
    s = MemoryStore()
    out = Gemini(ENV, s, client()).generate_json("t", "sys", "u", {})
    assert out == {"decisions": []}
    assert [(c["model"], c["ok"]) for c in s.ai_calls] == [("main", False), ("lite", True)]
    assert s.ai_calls[1]["prompt_tokens"] == 10


def test_both_fail_raises_and_cap_is_respected():
    s = MemoryStore()
    g = Gemini(ENV, s, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    with pytest.raises(AIUnavailable):
        g.generate_json("t", "s", "u", {})
    capped = Env.load({"GEMINI_API_KEY": "k", "GEMINI_MODEL": "main", "AI_DAILY_CALL_CAP": "1"})
    s2 = MemoryStore()
    g2 = Gemini(capped, s2, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    with pytest.raises(AIUnavailable):
        g2.generate_json("t", "s", "u", {})
    assert len(s2.ai_calls) == 1
