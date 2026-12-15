"""Local LLM access (Ollama) that can never break the workflow.

The service returns a validated Pydantic object or None. Callers always have a deterministic
fallback, so timeouts, malformed JSON, an offline Ollama or a failed guardrail all degrade
to template text instead of raising."""
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


@dataclass
class LLMResult:
    parsed: BaseModel | None
    error: str | None = None


class LLMService:
    def __init__(self, settings: Settings | None = None, invoke: Callable[[str, str], str] | None = None) -> None:
        self.settings = settings or get_settings()
        self._invoke = invoke or self._ollama_invoke
        self._cooldown_until = 0.0
        self._probe_cache: tuple[float, bool] | None = None
        self.last_error: str | None = None

    # -- status ------------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return self.settings.llm_provider.lower() == "ollama"

    def probe(self, timeout: float = 0.5, max_age: float = 30.0) -> bool:
        """Is Ollama reachable? Cached, because a refused connection can take seconds on Windows."""
        if not self.enabled:
            return False
        if self._probe_cache and time.monotonic() - self._probe_cache[0] < max_age:
            return self._probe_cache[1]
        try:
            reachable = httpx.get(f"{self.settings.ollama_base_url}/api/tags", timeout=timeout).status_code == 200
        except Exception:
            reachable = False
        self._probe_cache = (time.monotonic(), reachable)
        return reachable

    def provider_status(self, probe: bool = False) -> dict:
        reachable = self.probe() if probe else None
        active = "ollama" if self.enabled and reachable is not False and self.last_error is None else "deterministic"
        return {"configured_provider": self.settings.llm_provider, "active_provider": active,
                "model": self.settings.ollama_model, "ollama_reachable": reachable,
                "last_error": self.last_error}

    # -- generation ----------------------------------------------------------
    def generate(self, system: str, prompt: str, schema: type[T]) -> LLMResult:
        if not self.enabled:
            return LLMResult(None, "LLM provider disabled")
        if time.monotonic() < self._cooldown_until:
            return LLMResult(None, "LLM cooling down after a recent failure")
        try:
            raw = self._invoke(system, prompt)
            parsed = schema.model_validate(json.loads(raw))
            self.last_error = None
            return LLMResult(parsed)
        except (json.JSONDecodeError, ValidationError) as exc:
            error = f"malformed LLM response: {type(exc).__name__}"
        except Exception as exc:  # connection refused, timeout, model missing...
            error = f"{type(exc).__name__}: {exc}"
            self._cooldown_until = time.monotonic() + self.settings.llm_cooldown_seconds
        self.last_error = error
        logger.warning("LLM call failed, using deterministic fallback: %s", error)
        return LLMResult(None, error)

    def _ollama_invoke(self, system: str, prompt: str) -> str:
        from langchain_ollama import ChatOllama

        model = ChatOllama(base_url=self.settings.ollama_base_url, model=self.settings.ollama_model,
                           format="json", temperature=0, num_predict=self.settings.llm_max_tokens,
                           client_kwargs={"timeout": self.settings.llm_timeout_seconds})
        response = model.invoke([("system", system), ("human", prompt)])
        return response.content if isinstance(response.content, str) else str(response.content)


_default_service: LLMService | None = None


def get_llm_service() -> LLMService:
    global _default_service
    if _default_service is None:
        _default_service = LLMService()
    return _default_service
