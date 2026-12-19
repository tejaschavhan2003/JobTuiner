import json
import unittest

from jobtuiner.llm import OpenAICompatClient, AnthropicClient, make_llm, parse_json_object
from jobtuiner.tailor import build_manual_prompt


class TestParseJson(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(parse_json_object('{"a": 1}'), {"a": 1})

    def test_fenced(self):
        s = '```json\n{"rewrites": [{"id": "x", "text": "y"}]}\n```'
        self.assertEqual(parse_json_object(s), {"rewrites": [{"id": "x", "text": "y"}]})

    def test_with_chatter(self):
        s = 'Here you go!\n{"summary": "Great candidate."}\nHope that helps.'
        self.assertEqual(parse_json_object(s), {"summary": "Great candidate."})

    def test_garbage(self):
        self.assertEqual(parse_json_object("no json here"), {})


class TestMakeLLM(unittest.TestCase):
    def _cfg(self, provider):
        return {"llm": {"provider": provider, "model": "m", "host": "http://localhost:11434"}}

    def test_manual_returns_none(self):
        self.assertIsNone(make_llm(self._cfg("manual")))

    def test_disabled_returns_none(self):
        self.assertIsNone(make_llm(self._cfg("ollama"), enabled=False))

    def test_openai_needs_key(self):
        import os

        old = os.environ.pop("JT_LLM_API_KEY", None)
        try:
            client = make_llm(self._cfg("openai"))
            self.assertIsInstance(client, OpenAICompatClient)
            ok, detail = client.available()
            self.assertFalse(ok)
            self.assertIn("JT_LLM_API_KEY", detail)
        finally:
            if old is not None:
                os.environ["JT_LLM_API_KEY"] = old

    def test_anthropic_needs_key(self):
        import os

        old = os.environ.pop("JT_LLM_API_KEY", None)
        try:
            client = make_llm(self._cfg("anthropic"))
            self.assertIsInstance(client, AnthropicClient)
            ok, detail = client.available()
            self.assertFalse(ok)
        finally:
            if old is not None:
                os.environ["JT_LLM_API_KEY"] = old


class TestManualPrompt(unittest.TestCase):
    def _tailored(self):
        return {
            "headline": "DevOps Engineer",
            "summary": {"original": "DevOps engineer with Jenkins and Docker.", "text": "x", "source": "master"},
            "matched_keywords": ["jenkins", "docker"],
            "experience": [
                {
                    "company": "Miraki Labs",
                    "bullets": [
                        {"id": "miraki-cicd", "text": "Own CI/CD across 12+ repos.", "original_text": "Own CI/CD across 12+ repos.", "rewritten": False},
                    ],
                }
            ],
            "projects": [],
        }

    def _job(self):
        return {"id": 1, "title": "DevOps Engineer", "company": "Acme", "description": "Jenkins, Docker, Linux."}

    def test_prompt_contains_contract(self):
        p = build_manual_prompt(self._job(), self._tailored(), {"llm": {"max_rewrites": 4}})
        self.assertIn('"rewrites"', p)
        self.assertIn('"summary"', p)
        self.assertIn("miraki-cicd", p)
        self.assertIn("DevOps Engineer", p)
        self.assertIn("ONLY this JSON object", p)

    def test_prompt_respects_max_rewrites(self):
        cfg = {"llm": {"max_rewrites": 0}}
        p = build_manual_prompt(self._job(), self._tailored(), cfg)
        self.assertNotIn("miraki-cicd", p)


if __name__ == "__main__":
    unittest.main()
