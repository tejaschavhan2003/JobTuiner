"""Scoring: embedding similarity (model2vec, TF-IDF fallback) + lexical keyword coverage."""
from __future__ import annotations

import re
import sqlite3
from typing import Any

import numpy as np

from .config import fx_rates, resume_dir
from .db import upsert_score
from .filters import FilterRules, classify_title, derive_family_from_text
from .lexicon import extract_keywords
from .textutil import annual_inr, now_iso, parse_salary_text

DEFAULT_MODELS = [
    "minishlab/potion-base-8M",
    "minishlab/potion-base-32M",
    "minishlab/potion-retrieval-32M",
    "minishlab/M2V_base_output",
]


def chunk_text(text: str | None, max_chars: int = 1500) -> list[str]:
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return [""]
    if len(text) <= max_chars:
        return [text]
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    chunks: list[str] = []
    cur = ""
    for s in sentences:
        s = s.strip()
        if not s:
            continue
        if len(cur) + len(s) + 1 > max_chars and cur:
            chunks.append(cur)
            cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur:
        chunks.append(cur)
    return chunks or [text[:max_chars]]


class Embedder:
    """Wraps model2vec with a TF-IDF char-ngram fallback (scikit-learn)."""

    def __init__(self, model_name: str | None = None):
        self.requested = model_name or DEFAULT_MODELS[0]
        self.model_name = self.requested
        self.kind = "model2vec"
        self.model = None
        self.load_error = ""
        try:
            from model2vec import StaticModel

            names = [self.requested] if model_name else DEFAULT_MODELS
            last_err: Exception | None = None
            for name in names:
                try:
                    self.model = StaticModel.from_pretrained(name)
                    self.model_name = name
                    break
                except Exception as exc:  # try next fallback name
                    last_err = exc
            if self.model is None:
                raise last_err or RuntimeError("no embedding model available")
        except Exception as exc:
            self.kind = "tfidf"
            self.model = None
            self.load_error = f"{type(exc).__name__}: {exc}"

    @property
    def label(self) -> str:
        return f"{self.kind}:{self.model_name}"

    def encode(self, text: str) -> np.ndarray | None:
        if self.model is None:
            return None
        chunks = chunk_text(text or "")
        vecs = np.asarray(self.model.encode(chunks), dtype=np.float32)
        v = vecs.mean(axis=0)
        n = float(np.linalg.norm(v))
        return v / n if n > 0 else v

    def cosine_texts(self, query: str, texts: list[str]) -> list[float]:
        """Cosine similarity between query and each text."""
        if self.model is not None:
            q = self.encode(query)
            out = []
            for t in texts:
                v = self.encode(t)
                out.append(float(np.dot(q, v)) if q is not None and v is not None else 0.0)
            return out
        # TF-IDF fallback (character n-grams so short skill tokens still match)
        from sklearn.feature_extraction.text import TfidfVectorizer

        docs = [query or ""] + [t or "" for t in texts]
        try:
            mat = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, max_features=40000)
            X = mat.fit_transform(docs)
        except ValueError:
            return [0.0 for _ in texts]
        from sklearn.preprocessing import normalize

        X = normalize(X)
        q = X[0]
        sims = (X[1:] @ q.T).toarray().ravel()
        return [float(x) for x in sims]

    def cosine_query_job(self, query_vec: np.ndarray | None, job_text: str) -> float:
        """Mean cosine of query vector against chunks of the job text (model2vec only)."""
        if self.model is not None and query_vec is not None:
            chunks = chunk_text(job_text or "")
            vecs = np.asarray(self.model.encode(chunks), dtype=np.float32)
            norms = np.linalg.norm(vecs, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            sims = (vecs / norms) @ query_vec
            return float(np.mean(sims))
        # fallback: treat job as one document
        return self.cosine_texts(job_text or "", [""])[0] if False else 0.0


def load_master(cfg: dict) -> dict[str, Any]:
    import json

    p = resume_dir(cfg) / "master.json"
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def load_bullets(cfg: dict) -> list[dict[str, Any]]:
    import yaml

    p = resume_dir(cfg) / "bullets.yaml"
    with open(p, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return list(data.get("bullets", []))


def build_profile_text(master: dict, bullets: list[dict]) -> str:
    parts: list[str] = []
    basics = master.get("basics", {})
    if basics.get("summary"):
        parts.append(basics["summary"])
    if basics.get("label"):
        parts.append(basics["label"])
    for s in master.get("skills", []) or []:
        parts.append(f"{s.get('name', '')}: {', '.join(str(k) for k in s.get('keywords', []))}")
    for b in bullets:
        parts.append(str(b.get("text", "")))
    for w in master.get("work", []) or []:
        for h in w.get("highlights", []) or []:
            parts.append(str(h))
    for p in master.get("projects", []) or []:
        parts.append(str(p.get("name", "")) + ": " + str(p.get("description", "")))
        for h in p.get("highlights", []) or []:
            parts.append(str(h))
    return "\n".join(x for x in parts if x)


class Matcher:
    def __init__(self, cfg: dict, embedder: Embedder | None = None):
        self.cfg = cfg
        self.embedder = embedder or Embedder(cfg.get("scoring", {}).get("embedding_model"))
        self.master = load_master(cfg)
        self.bullets = load_bullets(cfg)
        self.profile_text = build_profile_text(self.master, self.bullets)
        self.resume_keywords = extract_keywords(self.profile_text)
        self.resume_vec = self.embedder.encode(self.profile_text) if self.embedder.model is not None else None

    def calibrate(self, cos: float) -> float:
        sc = self.cfg.get("scoring", {})
        lo = float(sc.get("cos_floor", 0.16))
        hi = float(sc.get("cos_ceil", 0.55))
        if hi <= lo:
            return max(0.0, min(1.0, cos))
        return max(0.0, min(1.0, (cos - lo) / (hi - lo)))

    def job_cosine(self, jd_text: str) -> float:
        if self.embedder.model is not None:
            return self.embedder.cosine_query_job(self.resume_vec, jd_text)
        # fallback: TF-IDF cosine for profile vs job
        return self.embedder.cosine_texts(self.profile_text, [jd_text])[0]


def score_job(conn: sqlite3.Connection, job: dict[str, Any], matcher: Matcher, cfg: dict) -> dict[str, Any]:
    sc = cfg.get("scoring", {})
    w_e = float(sc.get("embedding_weight", 0.45))
    w_k = float(sc.get("keyword_weight", 0.45))
    w_t = float(sc.get("title_weight", 0.10))
    title = job.get("title") or ""
    desc = job.get("description") or ""
    jd_text = f"{title}\n{desc}"

    cos = matcher.job_cosine(jd_text)
    embed01 = matcher.calibrate(cos) if matcher.embedder.model is not None else max(0.0, min(1.0, cos))

    jd_kw = extract_keywords(jd_text)
    matched = jd_kw & matcher.resume_keywords
    missing = jd_kw - matcher.resume_keywords
    kw01 = (len(matched) / len(jd_kw)) if jd_kw else 0.5

    title_kw = extract_keywords(title)
    title01 = min(1.0, len(title_kw & matcher.resume_keywords) / 2.0)

    total_w = w_e + w_k + w_t
    score = 100.0 * (w_e * embed01 + w_k * kw01 + w_t * title01) / total_w

    family = job.get("role_family")
    if not family:
        fam, reason = classify_title(title, FilterRules.from_config(cfg))
        family = fam if fam and not reason else derive_family_from_text(desc + "\n" + title)

    result = {
        "score": round(score, 1),
        "score_embed": round(embed01, 3),
        "score_keyword": round(kw01, 3),
        "score_title": round(title01, 3),
        "cosine": round(cos, 4),
        "role_family": family,
        "matched_keywords": matched,
        "missing_keywords": missing,
        "model": matcher.embedder.label,
        "scored_at": now_iso(),
    }
    upsert_score(
        conn,
        int(job["id"]),
        **{k: v for k, v in result.items() if k != "cosine"},
    )
    return result


def refresh_job_salary(job: dict[str, Any], cfg: dict) -> float | None:
    """Compute annual INR from structured fields, falling back to salary_text."""
    fx = fx_rates(cfg)
    mn = job.get("salary_min")
    mx = job.get("salary_max")
    cur = job.get("salary_currency")
    iv = job.get("salary_interval")
    if cur is None and job.get("salary_text"):
        a, b, c, i = parse_salary_text(job.get("salary_text"))
        if mn is None and mx is None:
            mn, mx, cur, iv = a, b, c, i
    return annual_inr(mn, mx, cur, iv, fx)
