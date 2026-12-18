"""Local LLM client (Ollama HTTP API) with strict, JSON-only prompts."""
from __future__ import annotations

import json
import re

import requests

from .lexicon import extract_keywords


class LLMError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, cfg: dict):
        llm = cfg.get("llm", {})
        self.host = str(llm.get("host", "http://localhost:11434")).rstrip("/")
        self.model = str(llm.get("model", "qwen2.5vl:7b"))
        self.timeout = float(llm.get("timeout_seconds", 300))
        self.temperature = float(llm.get("temperature", 0.2))
        self.num_ctx = int(llm.get("num_ctx", 4096))
        self.last_error = ""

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

    def chat(self, system: str, user: str, json_mode: bool = False) -> str:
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

    # ------------------------------------------------------------------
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
        content = self.chat(system, user, json_mode=True)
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
            content = self.chat(system, user, json_mode=True)
        except LLMError:
            return None
        parsed = parse_json_object(content)
        if isinstance(parsed, dict) and isinstance(parsed.get("summary"), str):
            return parsed["summary"].strip()
        return None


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
