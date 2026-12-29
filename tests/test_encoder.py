from __future__ import annotations

import math
import unittest

from dna.encoder import (
    CachedEncoder,
    HashedNgramEncoder,
    compute_content_hash,
    cosine_distance,
    cosine_similarity,
    normalize_text,
)


class TestEncoderAndCache(unittest.TestCase):
    def test_normalization_and_hash_determinism(self) -> None:
        a = "  DAG   commit\npointers  "
        b = "dag commit pointers"
        self.assertEqual(normalize_text(a), b)
        self.assertEqual(compute_content_hash(a), compute_content_hash(b))

    def test_unit_norm_and_semantic_ordering(self) -> None:
        enc = HashedNgramEncoder(dim=256)
        v_dag_1 = enc.encode("Validate DAG parent pointers and reject cycles.")
        v_dag_2 = enc.encode("Reject cycles and check DAG parent commit pointers.")
        v_cache = enc.encode("Tune LRU eviction policy and TTL cache memory.")

        norm = math.sqrt(sum(x * x for x in v_dag_1))
        self.assertAlmostEqual(norm, 1.0, places=5)

        sim_related = cosine_similarity(v_dag_1, v_dag_2)
        sim_unrelated = cosine_similarity(v_dag_1, v_cache)
        self.assertGreater(sim_related, sim_unrelated)

        dist_related = cosine_distance(v_dag_1, v_dag_2)
        dist_unrelated = cosine_distance(v_dag_1, v_cache)
        self.assertLess(dist_related, dist_unrelated)
        self.assertTrue(0.0 <= dist_related <= 1.0)
        self.assertTrue(0.0 <= dist_unrelated <= 1.0)

    def test_cache_hit_and_encoder_isolation(self) -> None:
        base_256 = HashedNgramEncoder(dim=256)
        cached = CachedEncoder(base_256, db_path=":memory:")

        text = "  SQLite WAL mode for   DnaStore  "
        v1 = cached.encode(text)
        v2 = cached.encode("sqlite wal mode for dnastore")

        self.assertEqual(v1, v2)
        self.assertEqual(cached.misses, 1)
        self.assertEqual(cached.hits, 1)

        # Different encoder_id must not collide with cached 256-d entry.
        base_128 = HashedNgramEncoder(dim=128)
        cached_128 = CachedEncoder(base_128, db_path=cached.db_path)
        # Note: :memory: is per-connection, so test isolation via distinct encoder_id on same cache:
        cached.encoder_id = "hashed-ngram-v1-d128-n3"
        cached.dim = 128
        cached.encoder = base_128
        v3 = cached.encode(text)
        self.assertEqual(len(v3), 128)
        self.assertEqual(cached.misses, 2)

        cached.close()
        cached_128.close()


if __name__ == "__main__":
    unittest.main()