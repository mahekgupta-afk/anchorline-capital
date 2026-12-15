"""Gemini JSON-mode client. Every call is logged with tokens and cost."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

import httpx

from .config import Env


class AIUnavailable(RuntimeError):
    pass


class Gemini:
    def __init__(self, env: Env, store, http: Optional[httpx.Client] = None):
        if not (env.gemini_api_key and env.gemini_model):
            raise AIUnavailable("GEMINI_API_KEY / GEMINI_MODEL not set")
        self.env, self.store = env, store
        self.http = http or httpx.Client(timeout=150)

    def cost(self, pin: int, pout: int) -> float:
        return (pin * self.env.gemini_price_in_per_m + pout * self.env.gemini_price_out_per_m) / 1e6

    def generate_json(self, purpose: str, system: str, user: str, schema: Dict[str, Any]) -> Dict[str, Any]:
        """Try the main model, then the fallback model. Every attempt is logged with tokens and cost."""
        models = [self.env.gemini_model]
        fb = self.env.gemini_fallback_model
        if fb and fb != self.env.gemini_model:
            models.append(fb)
        last: Optional[Exception] = None
        for m in models:
            if self.store.ai_calls_today() >= self.env.ai_daily_call_cap:
                raise AIUnavailable("daily AI call cap reached")
            try:
                return self._call(m, purpose, system, user, schema)
            except AIUnavailable as e:
                last = e
        raise AIUnavailable(str(last))

    def _call(self, m: str, purpose: str, system: str, user: str, schema: Dict[str, Any]) -> Dict[str, Any]:
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema,
                                     "temperature": 0.2}}
        row = {"purpose": purpose, "model": m, "ok": False}
        try:
            r = self.http.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                               headers={"x-goog-api-key": self.env.gemini_api_key}, json=body, timeout=75)
            r.raise_for_status()
            j = r.json()
            u = j.get("usageMetadata", {})
            pin, cand, th = u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0), u.get("thoughtsTokenCount", 0)
            row.update(prompt_tokens=pin, output_tokens=cand, thought_tokens=th, cost_usd=self.cost(pin, cand + th))
            out = json.loads(j["candidates"][0]["content"]["parts"][0]["text"])
            row["ok"] = True
            return out
        except Exception as e:
            row.setdefault("cost_usd", 0)
            row["detail"] = f"{type(e).__name__}: {str(e)[:150]}"
            raise AIUnavailable(row["detail"]) from e
        finally:
            self.store.log_ai_call(row)
