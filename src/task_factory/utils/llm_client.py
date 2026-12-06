"""Provider-agnostic LLM client: structured output, replay cache, usage log, budget guard.

Supports:
- gemini:    Google GenAI SDK (`google-genai`) with structured Pydantic JSON output + model fallback
- anthropic: Official Anthropic SDK (`anthropic`) with structured Pydantic JSON output
- manual:    File-based request/response fallback for offline/chat-assisted runs
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TypeVar

import yaml
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """Any problem with an LLM call: configuration, API, refusal or bad output."""


class ManualResponseNeeded(LLMError):
    """Manual provider: a request was written and now needs a reply file."""

    def __init__(self, stage: str, request_path: Path, response_path: Path) -> None:
        self.stage = stage
        self.request_path = request_path
        self.response_path = response_path
        super().__init__(
            f"Manual response needed for stage '{stage}'.\n"
            f"  Request : {request_path.as_posix()}\n"
            f"  Save the reply (unedited) as: {response_path.as_posix()}"
        )


@dataclass
class LLMResult:
    data: dict
    model: str
    input_tokens: int
    output_tokens: int
    stop_reason: str | None


class Provider(Protocol):
    name: str

    def generate_json(
        self, *, stage: str, model: str, system: str, user: str,
        schema: type[BaseModel], max_tokens: int, request_id: str,
    ) -> LLMResult: ...


class GeminiProvider:
    """Google Gemini API via the official google-genai SDK."""

    name = "gemini"

    def __init__(
        self,
        api_key_env: str = "GEMINI_API_KEY",
        fallback_models: list[str] | None = None,
    ) -> None:
        key = os.environ.get(api_key_env)
        if not key:
            raise LLMError(f"Environment variable {api_key_env} is not set.")
        from google import genai
        from google.genai import types

        self._types = types
        self._client = genai.Client(
            api_key=key,
            http_options=types.HttpOptions(timeout=60_000),
        )
        self._fallbacks = fallback_models or []

    def generate_json(
        self, *, stage: str, model: str, system: str, user: str,
        schema: type[BaseModel], max_tokens: int, request_id: str,
    ) -> LLMResult:
        config = self._types.GenerateContentConfig(
            system_instruction=system or None,
            max_output_tokens=max_tokens,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.2,
        )
        candidates = [model] + [m for m in self._fallbacks if m != model]
        response = None
        used_model = model
        last_exc: Exception | None = None

        for candidate_model in candidates:
            for attempt in range(2):
                try:
                    response = self._client.models.generate_content(
                        model=candidate_model,
                        contents=user,
                        config=config,
                    )
                    used_model = candidate_model
                    break
                except Exception as exc:
                    last_exc = exc
                    msg = str(exc)
                    msg_lower = msg.lower()
                    is_transient = any(
                        tok in msg_lower
                        for tok in (
                            "503",
                            "504",
                            "deadline_exceeded",
                            "unavailable",
                            "429",
                            "resource_exhausted",
                            "overloaded",
                            "disconnected",
                            "timeout",
                            "connection",
                            "reset",
                            "remoteprotocolerror",
                        )
                    )
                    if is_transient:
                        if attempt == 0 and "limit: 0" not in msg_lower and "504" not in msg_lower:
                            time.sleep(2)
                            continue
                        break  # immediately try next fallback model
                    raise LLMError(f"Gemini API error ({candidate_model}): {exc}") from exc
            if response is not None:
                break

        if response is None:
            raise LLMError(f"Gemini API error across models {candidates}: {last_exc}") from last_exc

        if not response.text:
            raise LLMError(f"Gemini ({used_model}) returned an empty response.")

        try:
            data = json.loads(response.text)
        except json.JSONDecodeError as exc:
            raise LLMError(f"Gemini ({used_model}) returned invalid JSON: {exc}") from exc

        usage = getattr(response, "usage_metadata", None)
        in_tokens = getattr(usage, "prompt_token_count", 0) or 0
        out_tokens = getattr(usage, "candidates_token_count", 0) or 0
        finish_reason = None
        if response.candidates:
            finish_reason = str(response.candidates[0].finish_reason)

        return LLMResult(
            data=data,
            model=used_model,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            stop_reason=finish_reason,
        )


class AnthropicProvider:
    """Claude API through the official Anthropic Python SDK."""

    name = "anthropic"

    def __init__(self, api_key_env: str = "ANTHROPIC_API_KEY") -> None:
        key = os.environ.get(api_key_env)
        if not key:
            raise LLMError(f"Environment variable {api_key_env} is not set.")
        import anthropic

        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=key, max_retries=3)

    def generate_json(
        self, *, stage: str, model: str, system: str, user: str,
        schema: type[BaseModel], max_tokens: int, request_id: str,
    ) -> LLMResult:
        params = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": user}],
            "output_format": schema,
        }
        if system:
            params["system"] = system
        try:
            response = self._client.messages.parse(**params)
        except self._anthropic.APIError as exc:
            raise LLMError(f"Claude API error: {exc}") from exc
        if response.stop_reason == "refusal":
            raise LLMError("The model refused this request (stop_reason=refusal).")
        if response.stop_reason == "max_tokens":
            raise LLMError(
                "Output was cut off (stop_reason=max_tokens); raise max_tokens for this stage."
            )
        parsed = response.parsed_output
        if parsed is None:
            raise LLMError("The response contained no parsed output.")
        return LLMResult(
            data=parsed.model_dump(),
            model=response.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            stop_reason=response.stop_reason,
        )


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _extract_json(raw: str) -> dict:
    """Pull one JSON object out of a chat reply (plain, fenced, or surrounded by prose)."""
    text = raw.strip()
    candidates = [text]
    candidates.extend(block.strip() for block in _FENCE.findall(text))
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise LLMError("The response file does not contain a valid JSON object.")


class ManualProvider:
    """Requests go to files; a person answers them with a chat assistant."""

    name = "manual"

    def __init__(self, directory: str = "data/llm_manual",
                 label: str = "manual reply (chat assistant)") -> None:
        self.requests_dir = Path(directory) / "requests"
        self.responses_dir = Path(directory) / "responses"
        self.label = label

    def generate_json(
        self, *, stage: str, model: str, system: str, user: str,
        schema: type[BaseModel], max_tokens: int, request_id: str,
    ) -> LLMResult:
        short = request_id[:16]
        request_path = self.requests_dir / f"{stage}__{short}.md"
        response_path = self.responses_dir / f"{stage}__{short}.json"
        if response_path.is_file():
            data = _extract_json(response_path.read_text(encoding="utf-8"))
            return LLMResult(data, self.label, 0, 0, "manual")
        self.requests_dir.mkdir(parents=True, exist_ok=True)
        self.responses_dir.mkdir(parents=True, exist_ok=True)
        schema_text = json.dumps(schema.model_json_schema(), indent=2, ensure_ascii=False)
        body = (
            f"# LLM request: stage '{stage}' (id {short})\n\n"
            "HOW TO ANSWER\n"
            "1. Paste everything below the dashed line into a chat assistant (new chat).\n"
            "2. Save the assistant's reply UNEDITED as this file:\n"
            f"   {response_path.as_posix()}\n"
            "3. Re-run the pipeline command.\n\n"
            "--------------------------------------------------------------------\n\n"
            f"{system}\n\n{user}\n\n"
            "Reply with ONLY one JSON object, no commentary, matching this JSON Schema:\n\n"
            f"```json\n{schema_text}\n```\n"
        )
        with request_path.open("w", encoding="utf-8", newline="\n") as f:
            f.write(body)
        raise ManualResponseNeeded(stage, request_path, response_path)


def _cache_key(model: str, system: str, user: str,
               schema: type[BaseModel], max_tokens: int) -> str:
    payload = json.dumps(
        {
            "model": model,
            "system": system,
            "user": user,
            "schema": schema.model_json_schema(),
            "max_tokens": max_tokens,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class LLMClient:
    """Call the model for a named pipeline stage and get a validated Pydantic object back."""

    def __init__(self, config_path: str = "config/model_config.yaml",
                 provider: Provider | None = None) -> None:
        path = Path(config_path)
        if not path.is_file():
            raise LLMError(f"Model config not found: {path}")
        cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.provider_name = os.environ.get("LLM_PROVIDER") or cfg.get("provider", "gemini")
        self.mode = os.environ.get("LLM_MODE") or cfg.get("mode", "auto")
        if self.mode not in ("live", "replay", "auto"):
            raise LLMError(f"Unknown mode '{self.mode}' (use live, replay or auto).")

        self._providers_cfg = cfg.get("providers", {})
        provider_block = self._providers_cfg.get(self.provider_name, {})
        self.stages = provider_block.get("stages") or cfg.get("stages", {})

        self.cache_dir = Path(cfg.get("cache_dir", "cache/llm"))
        self.usage_log = Path(cfg.get("usage_log", "data/logs/llm_usage.jsonl"))
        self.max_live_calls = int(cfg.get("max_live_calls_per_run", 150))
        self._provider = provider
        self.provider_calls = 0
        self.cache_hits = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def _get_provider(self) -> Provider:
        if self._provider is None:
            p_cfg = self._providers_cfg.get(self.provider_name, {})
            if self.provider_name == "gemini":
                self._provider = GeminiProvider(
                    p_cfg.get("api_key_env", "GEMINI_API_KEY"),
                    p_cfg.get("fallback_models", []),
                )
            elif self.provider_name == "anthropic":
                self._provider = AnthropicProvider(p_cfg.get("api_key_env", "ANTHROPIC_API_KEY"))
            elif self.provider_name == "manual":
                self._provider = ManualProvider(
                    p_cfg.get("directory", "data/llm_manual"),
                    p_cfg.get("label", "manual reply (chat assistant)"),
                )
            else:
                raise LLMError(f"Unsupported provider: {self.provider_name}")
        return self._provider

    @staticmethod
    def _validate(schema: type[T], data: dict) -> T:
        try:
            return schema.model_validate(data)
        except ValidationError as exc:
            raise LLMError(f"Response did not match the schema: {exc}") from exc

    def _log(self, stage: str, model: str, input_tokens: int,
             output_tokens: int, cache_hit: bool, source: str) -> None:
        self.usage_log.parent.mkdir(parents=True, exist_ok=True)
        line = {
            "stage": stage,
            "model": model,
            "source": source,
            "cache_hit": cache_hit,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        }
        with self.usage_log.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(line) + "\n")

    def generate(self, stage: str, system: str, user: str, schema: type[T]) -> T:
        if stage not in self.stages:
            raise LLMError(f"Unknown stage '{stage}'. Known stages: {', '.join(self.stages)}")
        model = self.stages[stage]["model"]
        max_tokens = int(self.stages[stage].get("max_tokens", 4096))
        key = _cache_key(model, system, user, schema, max_tokens)
        cache_file = self.cache_dir / f"{key}.json"

        if self.mode in ("replay", "auto") and cache_file.is_file():
            record = json.loads(cache_file.read_text(encoding="utf-8"))
            value = self._validate(schema, record["data"])
            self.cache_hits += 1
            self._log(stage, record["model"], 0, 0, True, record.get("provider", "unknown"))
            return value

        if self.mode == "replay":
            raise LLMError(
                f"Replay mode: no cached response for stage '{stage}' (request {key[:12]})."
            )

        if self.provider_calls >= self.max_live_calls:
            raise LLMError(
                f"Budget guard: reached {self.max_live_calls} provider calls in this run."
            )

        result = self._get_provider().generate_json(
            stage=stage, model=model, system=system, user=user,
            schema=schema, max_tokens=max_tokens, request_id=key,
        )
        value = self._validate(schema, result.data)
        self.provider_calls += 1
        self.input_tokens += result.input_tokens
        self.output_tokens += result.output_tokens
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        record = {
            "stage": stage,
            "provider": self.provider_name,
            "model": result.model,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "data": result.data,
        }
        with cache_file.open("w", encoding="utf-8", newline="\n") as f:
            json.dump(record, f, indent=2, ensure_ascii=False)
            f.write("\n")
        self._log(stage, result.model, result.input_tokens, result.output_tokens,
                  False, self.provider_name)
        return value

    def summary(self) -> dict:
        return {
            "mode": self.mode,
            "provider": self.provider_name,
            "provider_calls": self.provider_calls,
            "cache_hits": self.cache_hits,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
        }