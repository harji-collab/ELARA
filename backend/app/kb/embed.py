"""Embedding providers behind one interface. Vectors are always 768-d and L2-normalised."""
import hashlib
import math
import re
from typing import Protocol

import httpx

from ..config import get_settings

DIM = 768


class Embedder(Protocol):
    name: str
    simulated: bool
    min_score: float  # similarity below this is treated as "no relevant knowledge"

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


def _normalize(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


STOP = set("a an the is are was were be to of in on at for and or do does did i you we they it this that with my your our "
           "can could would will shall please me have has what when where which how who there about any".split())


class LocalHashEmbedder:
    """Deterministic lexical embedder (hashed words + character n-grams). Needs no API key and works for
    Tamil script. It matches on shared vocabulary rather than meaning, so use Gemini embeddings in production."""
    name = "local-hash-v1"
    simulated = True
    min_score = 0.26

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * DIM
        words = [w for w in re.findall(r"\w+", text.lower()) if w not in STOP]
        feats: list[tuple[str, float]] = []
        for w in words:
            feats.append((w, 1.0))
            if len(w) >= 4:
                feats += [(f"#{w[i:i + 3]}", 0.35) for i in range(len(w) - 2)]
        for f, wt in feats:
            h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "big")
            v[h % DIM] += wt if (h >> 62) & 1 else -wt
        return _normalize([math.copysign(math.log1p(abs(x)), x) for x in v])

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class GeminiEmbedder:
    simulated = False
    min_score = 0.55

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model
        self.name = model

    def _batch(self, texts: list[str], task: str) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 50):
            body = {"requests": [{"model": f"models/{self.model}", "content": {"parts": [{"text": t}]},
                                  "taskType": task, "outputDimensionality": DIM} for t in texts[i:i + 50]]}
            r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:batchEmbedContents",
                           json=body, headers={"x-goog-api-key": self.api_key}, timeout=60)
            if r.status_code != 200:
                raise RuntimeError(f"Embedding API HTTP {r.status_code}: {r.text[:200]}")
            out += [_normalize(e["values"]) for e in r.json()["embeddings"]]
        return out

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._batch(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        return self._batch([text], "RETRIEVAL_QUERY")[0]


def get_embedder() -> Embedder:
    s = get_settings()
    if s.gemini_api_key and s.active_llm != "simulated":
        return GeminiEmbedder(s.gemini_api_key, s.gemini_embedding_model)
    return LocalHashEmbedder()
