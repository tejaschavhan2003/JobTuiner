"""Pluggable LLM clients: Ollama (local), OpenAI-compatible APIs, Anthropic, or manual mode.

API keys are NEVER stored in config.toml - they come from an environment variable
(default JT_LLM_API_KEY). All providers expose the same interface:

    client.available() -> (ok, detail)
    client.rewrite_bullets(job_title, keywords, bullets) -> dict[id, text]
    client.write_summary(master_summary, role_label, keywords, bullets) -> str | None
"""
from __future__ import annotations

import json
import os
import re

import requests

from .lexicon import extract_keywords


class LLMError(RuntimeError):
    pass


def parse_json_object(content: str) -> dict:
    if not content:
        return {}
    s = content.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else {}
    except ValueError:
        pass
    start = s.find("{")
    end = s.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(s[start : end + 1])
            return obj if isinstance(obj, dict) else {}
        except ValueError:
            return {}
    return {}


def resume_numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text or ""))


def resume_keywords(text: str) -> set[str]:
    return extract_keywords(text or "")


class LLMClient:
    """Base class with the shared prompts; subclasses implement _chat + available."""

    provider = "base"

    def __init__(self, cfg: dict):
        llm = cfg.get("llm", {})
        self.model = str(llm.get("model", ""))
        self.timeout = float(llm.get("timeout_seconds", 300))
        self.temperature = float(llm.get("temperature", 0.2))
        self.num_ctx = int(llm.get("num_ctx", 4096))
        self.last_error = ""

    # -- interface ------------------------------------------------------
    def available(self) -> tuple[bool, str]:
        raise NotImplementedError

    def _chat(self, system: str, user: str, json_mode: bool = False) -> str:
        raise NotImplementedError

    # -- shared high-level prompts --------------------------------------
    def rewrite_bullets(self, job_title: str, keywords: list[str], bullets: list[dict]) -> dict[str, str]:
        if not bullets:
            return {}
        system = (
            "You are a resume editor who ONLY rewords existing resume bullets. "
            "Hard rules: never add a technology, tool, metric, number, employer, responsibility or claim "
            "that is not present in the original bullet. Keep every number identical. "
            "Keep bullets concise (max ~32 words), ATS-friendly, starting with a strong action verb. "
            "Use a keyword from the list only if the original bullet already demonstrates it. "
            "Return JSON only."
        )
        data = {
            "job_title": job_title,
            "keywords": keywords[:30],
            "bullets": bullets,
        }
        user = (
            "Rewrite each bullet below for this job. Return exactly this JSON shape: "
            '{"rewrites": [{"id": "<bullet id>", "text": "<rewritten bullet>"}]}\n\n'
            + json.dumps(data, ensure_ascii=True)
        )
        content = self._chat(system, user, json_mode=True)
        parsed = parse_json_object(content)
        out: dict[str, str] = {}
        for item in parsed.get("rewrites", []) if isinstance(parsed, dict) else []:
            if isinstance(item, dict) and item.get("id") and isinstance(item.get("text"), str):
                out[str(item["id"])] = item["text"].strip()
        return out

    def write_summary(self, master_summary: str, family_label: str, keywords: list[str], bullets: list[str]) -> str | None:
        system = (
            "You are a resume editor writing a short professional summary. "
            "Hard rules: use only facts, skills and numbers present in the provided resume material; "
            "never add a technology, employer, metric or claim that is not in the material. "
            "Write 2 sentences, at most 45 words, in first person without 'I' (e.g. 'DevOps engineer who ...'). "
            "Return JSON only."
        )
        user = (
            "Write the summary for the target role. Return exactly: {\"summary\": \"...\"}\n\n"
            + json.dumps(
                {
                    "target_role": family_label,
                    "job_keywords": keywords[:25],
                    "current_summary": master_summary,
                    "selected_bullets": bullets[:6],
                },
                ensure_ascii=True,
            )
        )
        try:
            content = self._chat(system, user, json_mode=True)
        except LLMError:
            return None
        parsed = parse_json_object(content)
        if isinstance(parsed, dict) and isinstance(parsed.get("summary"), str):
            return parsed["summary"].strip()
        return None


class OllamaClient(LLMClient):
    provider = "ollama"

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        llm = cfg.get("llm", {})
        self.host = str(llm.get("host", "http://localhost:11434")).rstrip("/")
        if not self.model:
            self.model = "qwen2.5vl:7b"

    def available(self) -> tuple[bool, str]:
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=5)
            r.raise_for_status()
            tags = [str(m.get("name", "")) for m in r.json().get("models", [])]
        except Exception as exc:
            self.last_error = f"ollama unreachable: {exc}"
            return False, self.last_error
        if self.model in tags:
            return True, self.model
        base = self.model.split(":")[0]
        for t in tags:
            if t.split(":")[0] == base:
                self.model = t
                return True, t
        return False, f"model '{self.model}' not installed (tags: {', '.join(tags) or 'none'})"

    def _chat(self, system: str, user: str, json_mode: bool = False) -> str:
        payload: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {"temperature": self.temperature, "num_ctx": self.num_ctx},
        }
        if json_mode:
            payload["format"] = "json"
        try:
            r = requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
            r.raise_for_status()
            data = r.json()
            content = ((data.get("message") or {}).get("content") or "").strip()
        except Exception as exc:
            self.last_error = f"ollama call failed: {exc}"
            raise LLMError(self.last_error) from exc
        if not content:
            raise LLMError("ollama returned empty response")
        return content


class OpenAICompatClient(LLMClient):
    """OpenAI-compatible chat API: OpenAI, Groq, DeepSeek, OpenRouter, LM Studio, vLLM..."""

    provider = "openai"

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        llm = cfg.get("llm", {})
        self.base_url = str(llm.get("base_url", "https://api.openai.com/v1")).rstrip("/")
        self.key_env = str(llm.get("api_key_env", "JT_LLM_API_KEY"))
        self.api_key = os.environ.get(self.key_env, "").strip()
        if not self.model:
            self.model = "gpt-4o-mini"

    def available(self) -> tuple[bool, str]:
        if not self.api_key:
            return False, f"environment variable {self.key_env} is not set (API key required)"
        try:
            r = requests.get(
                f"{self.base_url}/models",
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=15,
            )
        except Exception as exc:
            self.last_error = f"unreachable: {exc}"
            return False, self.last_error
        if r.status_code in (401, 403):
            return False, "API key rejected (401/403)"
        if r.status_code != 200:
            # some compatible servers do not implement /models; assume the key works
            return True, f"{self.model} @ {self.base_url} (model list unavailable, HTTP {r.status_code})"
        names = [str(m.get("id", "")) for m in (r.json().get("data") or [])]
        if names and self.model not in names and not any(n.startswith(self.model) for n in names):
            return False, f"model '{self.model}' not offered here (try one of: {', '.join(names[:8])})"
        return True, f"{self.model} @ {self.base_url}"

    def _chat(self, system: str, user: str, json_mode: bool = False) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.temperature,
        }
        try:
            r = requests.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
                timeout=self.timeout,
            )
            r.raise_for_status()
            choices = r.json().get("choices") or []
            content = ((choices[0].get("message") or {}).get("content") or "").strip() if choices else ""
        except Exception as exc:
            self.last_error = f"API call failed: {exc}"
            raise LLMError(self.last_error) from exc
        if not content:
            raise LLMError("API returned empty response")
        return content


class AnthropicClient(LLMClient):
    provider = "anthropic"

    BASE = "https://api.anthropic.com"

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        llm = cfg.get("llm", {})
        self.key_env = str(llm.get("api_key_env", "JT_LLM_API_KEY"))
        self.api_key = os.environ.get(self.key_env, "").strip()
        if not self.model:
            self.model = "claude-3-5-haiku-latest"

    def available(self) -> tuple[bool, str]:
        if not self.api_key:
            return False, f"environment variable {self.key_env} is not set (API key required)"
        try:
            r = requests.get(
                f"{self.BASE}/v1/models",
                headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
                timeout=15,
            )
        except Exception as exc:
            self.last_error = f"unreachable: {exc}"
            return False, self.last_error
        if r.status_code in (401, 403):
            return False, "API key rejected (401/403)"
        return True, f"{self.model} @ anthropic"

    def _chat(self, system: str, user: str, json_mode: bool = False) -> str:
        payload = {
            "model": self.model,
            "max_tokens": 1500,
            "temperature": self.temperature,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        try:
            r = requests.post(
                f"{self.BASE}/v1/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json=payload,
                timeout=self.timeout,
            )
            r.raise_for_status()
            blocks = r.json().get("content") or []
            content = "".join(str(b.get("text", "")) for b in blocks if isinstance(b, dict)).strip()
        except Exception as exc:
            self.last_error = f"API call failed: {exc}"
            raise LLMError(self.last_error) from exc
        if not content:
            raise LLMError("API returned empty response")
        return content


def make_llm(cfg: dict, enabled: bool | None = None) -> LLMClient | None:
    """Factory. Returns None for 'manual' mode or when LLM is disabled."""
    llm = cfg.get("llm", {})
    if enabled is None:
        enabled = llm.get("enabled", True)
    if not enabled:
        return None
    provider = str(llm.get("provider", "ollama")).lower().strip()
    if provider in ("manual", "none", "off", ""):
        return None
    if provider == "openai":
        return OpenAICompatClient(cfg)
    if provider == "anthropic":
        return AnthropicClient(cfg)
    return OllamaClient(cfg)
