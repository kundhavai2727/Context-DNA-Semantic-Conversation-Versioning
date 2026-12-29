from __future__ import annotations

import json
import unittest
from pathlib import Path

from dna.schema import ConceptDelta, DnaCommit, DriftReport, TurnSpec

FIXTURE_DIR = Path(__file__).resolve().parent


class TestConv01PivotContracts(unittest.TestCase):
    def test_turns_jsonl_loads_and_matches_baseline(self) -> None:
        turns_path = FIXTURE_DIR / "turns.jsonl"
        baseline_path = FIXTURE_DIR / "expected_baseline.json"

        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        raw_lines = [
            line for line in turns_path.read_text(encoding="utf-8").splitlines() if line.strip()
        ]
        turns = [TurnSpec.from_dict(json.loads(line)) for line in raw_lines]

        self.assertEqual(len(turns), baseline["turn_count"])
        self.assertEqual(turns[0].turn_id, baseline["root_turn_id"])
        self.assertIsNone(turns[0].parent_turn_id)
        self.assertEqual(turns[-1].turn_id, baseline["leaf_turn_id"])

        by_id = {t.turn_id: t for t in turns}
        for turn in turns[1:]:
            self.assertIn(turn.parent_turn_id, by_id)

        for turn in turns:
            low, high = baseline["drift_bounds"][turn.turn_id]
            self.assertGreaterEqual(low, 0.0)
            self.assertLessEqual(high, 1.0)
            self.assertLessEqual(low, high)

    def test_schema_round_trip_serialization(self) -> None:
        delta = ConceptDelta(
            added=["lru_cache"],
            retained=["embeddings"],
            dropped=["dag_commit"],
            dormant_recalled=["parent_turn_id"],
        )
        commit = DnaCommit(
            commit_id="c3",
            parent_commit_id="c2",
            turn_id="t3",
            content_hash="sha256_demo_hash",
            drift_score=0.78,
            delta=delta,
        )
        report = DriftReport(
            commit_id="c3",
            window_size=3,
            mean_drift=0.52,
            is_pivot=True,
            forgotten_concepts=["dag_commit"],
        )

        self.assertEqual(ConceptDelta.from_dict(delta.to_dict()), delta)
        self.assertEqual(DnaCommit.from_dict(commit.to_dict()), commit)
        self.assertEqual(DriftReport.from_dict(report.to_dict()), report)

    def test_rejects_self_loops_and_invalid_drift(self) -> None:
        with self.assertRaises(ValueError):
            TurnSpec(
                turn_id="t1",
                session_id="s_dna_01",
                role="user",
                text="loop",
                timestamp_ist="2026-12-28T15:00:00+05:30",
                parent_turn_id="t1",
            )

        with self.assertRaises(ValueError):
            DnaCommit(
                commit_id="c1",
                parent_commit_id="c1",
                turn_id="t1",
                content_hash="h1",
                drift_score=0.2,
                delta=ConceptDelta(),
            )

        with self.assertRaises(ValueError):
            DnaCommit(
                commit_id="c2",
                parent_commit_id="c1",
                turn_id="t2",
                content_hash="h2",
                drift_score=1.5,
                delta=ConceptDelta(),
            )


if __name__ == "__main__":
    unittest.main()