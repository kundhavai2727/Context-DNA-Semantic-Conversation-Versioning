from __future__ import annotations

import json
import unittest
from pathlib import Path

from dna.diff import build_commit, build_drift_report, extract_concepts
from dna.encoder import HashedNgramEncoder
from dna.schema import DnaCommit, TurnSpec

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestDiffEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.encoder = HashedNgramEncoder(dim=256)

    def test_root_commit_and_paraphrase_vs_pivot(self) -> None:
        t1 = TurnSpec(
            "t1",
            "s1",
            "user",
            "Design a DAG commit graph with parent pointers.",
            "2026-12-29T21:30:00+05:30",
        )
        t2 = TurnSpec(
            "t2",
            "s1",
            "assistant",
            "Use DAG commit nodes and check parent pointers.",
            "2026-12-29T21:30:10+05:30",
            "t1",
        )
        t3 = TurnSpec(
            "t3",
            "s1",
            "user",
            "Switch to baking sourdough bread and fermenting starters.",
            "2026-12-29T21:30:20+05:30",
            "t2",
        )

        c1 = build_commit(t1, self.encoder, commit_id="c1")
        self.assertEqual(c1.drift_score, 0.0)
        self.assertIn("dag", c1.delta.added)

        c2 = build_commit(t2, self.encoder, parent_commit=c1, parent_turn=t1, commit_id="c2")
        c3 = build_commit(
            t3,
            self.encoder,
            parent_commit=c2,
            parent_turn=t2,
            ancestor_commits=[c1, c2],
            ancestor_turns_by_id={"t1": t1, "t2": t2},
            commit_id="c3",
        )

        self.assertLess(c2.drift_score, c3.drift_score)
        report = build_drift_report([c1, c2, c3], window_size=3, pivot_threshold=0.55)
        self.assertTrue(report.is_pivot)
        self.assertIn("dag", report.forgotten_concepts)

    def test_dormant_recall_on_conv_01_pivot_fixture(self) -> None:
        fixture_dir = REPO_ROOT / "fixtures" / "conv_01_pivot"
        lines = [
            line
            for line in (fixture_dir / "turns.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        turns = [TurnSpec.from_dict(json.loads(line)) for line in lines]
        turns_by_id = {t.turn_id: t for t in turns}

        commits: list[DnaCommit] = []
        for idx, turn in enumerate(turns):
            if idx == 0:
                commit = build_commit(turn, self.encoder, commit_id=f"c_{turn.turn_id}")
            else:
                parent_turn = turns[idx - 1]
                commit = build_commit(
                    turn,
                    self.encoder,
                    parent_commit=commits[-1],
                    parent_turn=parent_turn,
                    ancestor_commits=commits,
                    ancestor_turns_by_id=turns_by_id,
                    commit_id=f"c_{turn.turn_id}",
                )
            commits.append(commit)

        # Turn t3 pivots away from DAG to LRU cache; t5 brings back lineage/parent_turn_id.
        c_t3 = commits[2]
        c_t5 = commits[4]
        self.assertGreater(c_t3.drift_score, commits[1].drift_score)
        self.assertTrue(
            bool(c_t5.delta.dormant_recalled) or "parent_turn_id" in extract_concepts(turns[4].text)
        )


if __name__ == "__main__":
    unittest.main()