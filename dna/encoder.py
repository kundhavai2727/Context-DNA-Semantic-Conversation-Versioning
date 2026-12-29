from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import Union
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
DbPath = Union[str, Path]

_WORD_RE = re.compile(r"[a-z0-9_]+")


def normalize_text(text: str) -> str:
    """Lowercase and collapse whitespace so formatting noise doesn't break cache keys."""
    return " ".join(text.lower().strip().split())


def compute_content_hash(text: str) -> str:
    """Deterministic SHA-256 digest of normalized text (used for commits & cache keys)."""
    normalized = normalize_text(text)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if len(vec_a) != len(vec_b):
        raise ValueError(f"Vector dimension mismatch: {len(vec_a)} != {len(vec_b)}")
    if not vec_a:
        return 0.0

    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0

    return max(-1.0, min(1.0, dot / (norm_a * norm_b)))


def cosine_distance(vec_a: list[float], vec_b: list[float]) -> float:
    """Semantic distance in [0.0, 1.0]: 0.0 = identical direction, 1.0 = orthogonal/opposite."""
    sim = cosine_similarity(vec_a, vec_b)
    dist = 1.0 - sim
    return max(0.0, min(1.0, dist))


class SemanticEncoder(ABC):
    """Interface so local hashing, neural models, or APIs share one contract."""

    encoder_id: str
    dim: int

    @abstractmethod
    def encode(self, text: str) -> list[float]:
        """Return an L2-normalized embedding vector for text."""


class HashedNgramEncoder(SemanticEncoder):
    """Zero-dependency, deterministic word + character n-gram encoder using blake2b."""

    def __init__(self, dim: int = 256, ngram_n: int = 3) -> None:
        if dim < 8:
            raise ValueError("dim must be >= 8")
        if ngram_n < 1:
            raise ValueError("ngram_n must be >= 1")
        self.dim = dim
        self.ngram_n = ngram_n
        self.encoder_id = f"hashed-ngram-v1-d{dim}-n{ngram_n}"

    def _features(self, text: str) -> list[str]:
        normalized = normalize_text(text)
        words = _WORD_RE.findall(normalized)
        feats: list[str] = [f"w:{w}" for w in words]

        # Word bigrams capture local phrase context (e.g., "dag_commit").
        for i in range(len(words) - 1):
            feats.append(f"bg:{words[i]}_{words[i + 1]}")

        # Character n-grams handle plurals/morphology (e.g., "commit" vs "commits").
        for w in words:
            padded = f"<{w}>"
            if len(padded) <= self.ngram_n:
                feats.append(f"c:{padded}")
            else:
                for i in range(len(padded) - self.ngram_n + 1):
                    feats.append(f"c:{padded[i:i + self.ngram_n]}")

        return feats

    def encode(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        features = self._features(text)
        if not features:
            return vec

        for feat in features:
            # 16-byte blake2b digest: first 8 bytes -> bucket, 9th byte -> sign bit.
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=16).digest()
            bucket = int.from_bytes(digest[:8], "little") % self.dim
            sign = 1.0 if (digest[8] & 1) == 0 else -1.0
            vec[bucket] += sign

        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0.0:
            vec = [x / norm for x in vec]
        return vec


class CachedEncoder(SemanticEncoder):
    """Content-addressed SQLite cache wrapping any SemanticEncoder."""

    def __init__(self, encoder: SemanticEncoder, db_path: DbPath = ":memory:") -> None:
        self.encoder = encoder
        self.encoder_id = encoder.encoder_id
        self.dim = encoder.dim
        self.db_path = str(db_path)

        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_cache_table()

        self.hits = 0
        self.misses = 0

    def _init_cache_table(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS embedding_cache (
                    encoder_id TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    dim INTEGER NOT NULL,
                    vector_json TEXT NOT NULL,
                    created_ist TEXT NOT NULL,
                    PRIMARY KEY (encoder_id, content_hash)
                );
                """
            )

    def encode(self, text: str) -> list[float]:
        content_hash = compute_content_hash(text)

        row = self._conn.execute(
            """
            SELECT vector_json
            FROM embedding_cache
            WHERE encoder_id = ? AND content_hash = ?;
            """,
            (self.encoder_id, content_hash),
        ).fetchone()

        if row is not None:
            self.hits += 1
            return [float(x) for x in json.loads(row["vector_json"])]

        self.misses += 1
        vec = self.encoder.encode(text)
        now_ist = datetime.now(IST).isoformat(timespec="seconds")

        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO embedding_cache (
                    encoder_id, content_hash, dim, vector_json, created_ist
                ) VALUES (?, ?, ?, ?, ?);
                """,
                (self.encoder_id, content_hash, len(vec), json.dumps(vec), now_ist),
            )
        return vec

    def close(self) -> None:
        self._conn.close()