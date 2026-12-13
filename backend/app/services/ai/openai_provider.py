"""OpenAI and Azure OpenAI chat providers (structured JSON output, temperature 0)."""
from __future__ import annotations

import json
import time

from app.services.ai.llm_base import LLMResult


class _ChatJSONProvider:
    name = "openai"

    def __init__(self, client, model: str):
        self._client = client
        self.model = model

    def _extra(self, task: str) -> dict:
        """Provider-specific request options (none by default)."""
        return {}

    def _create(self, task: str, **kw):
        extra = self._extra(task)
        if not extra:
            return self._client.chat.completions.create(**kw)
        try:
            return self._client.chat.completions.create(**kw, extra_body=extra)
        except Exception as e:                  # option not accepted: same request without it
            if getattr(e, "status_code", None) != 400:
                raise
            return self._client.chat.completions.create(**kw)

    def complete_json(self, *, system: str, user: str, schema: dict, schema_name: str, task: str) -> LLMResult:
        t0 = time.monotonic()
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        try:
            resp = self._create(task, model=self.model, temperature=0, messages=messages,
                                response_format={"type": "json_schema",
                                                 "json_schema": {"name": schema_name, "schema": schema, "strict": True}})
        except Exception as e:  # some OpenAI-compatible models only support plain JSON mode
            if getattr(e, "status_code", None) != 400:
                raise
            messages[0]["content"] = (system + "\n\nReturn ONLY a JSON object that matches this JSON schema:\n"
                                      + json.dumps(schema))
            resp = self._create(task, model=self.model, temperature=0, messages=messages,
                                response_format={"type": "json_object"})
        content = resp.choices[0].message.content or "{}"
        return LLMResult(data=json.loads(content), provider=self.name, model=self.model,
                         latency_ms=int((time.monotonic() - t0) * 1000))


class OpenAIProvider(_ChatJSONProvider):
    name = "openai"

    @classmethod
    def from_settings(cls, s):
        from openai import OpenAI
        if not s.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required for LLM_PROVIDER=openai")
        return cls(OpenAI(api_key=s.openai_api_key, timeout=s.llm_timeout_seconds), s.openai_model)


class AzureOpenAIProvider(_ChatJSONProvider):
    """Recommended for production: deploy in an Indian Azure region with data-retention controls."""
    name = "azure"

    @classmethod
    def from_settings(cls, s):
        from openai import AzureOpenAI
        if not (s.azure_openai_endpoint and s.azure_openai_api_key and s.azure_openai_chat_deployment):
            raise RuntimeError("AZURE_OPENAI_ENDPOINT, _API_KEY and _CHAT_DEPLOYMENT are required")
        client = AzureOpenAI(azure_endpoint=s.azure_openai_endpoint, api_key=s.azure_openai_api_key,
                             api_version=s.azure_openai_api_version, timeout=s.llm_timeout_seconds)
        return cls(client, s.azure_openai_chat_deployment)


class GroqProvider(_ChatJSONProvider):
    """Free tier, no card needed. Use only with test data: narration leaves your infrastructure."""
    name = "groq"
    # gpt-oss thinks before answering; its thinking counts against the free per-minute token limit. Drafting uses
    # GROQ_DRAFT_EFFORT (default low, for the free tier; medium on a paid plan); everything else gets low effort.
    EFFORT = {"draft": "medium"}

    def _extra(self, task: str) -> dict:
        if "gpt-oss" not in self.model:
            return {}
        return {"reasoning_effort": self.EFFORT.get(task, "low"), "include_reasoning": False}

    @classmethod
    def from_settings(cls, s, model: str | None = None):
        from openai import OpenAI
        if not s.groq_api_key:
            raise RuntimeError("GROQ_API_KEY is required for LLM_PROVIDER=groq")
        # One client retry only: when the free limit is used up we switch models instead of waiting.
        p = cls(OpenAI(api_key=s.groq_api_key, base_url=s.groq_base_url, timeout=s.llm_timeout_seconds,
                       max_retries=1), model or s.groq_model)
        # free tier: low effort keeps the statement request inside the per-minute token limit (GROQ_DRAFT_EFFORT)
        p.EFFORT = {"draft": getattr(s, "groq_draft_effort", "low"), "draft_retry": "medium"}
        return p
