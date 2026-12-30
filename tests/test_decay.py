from __future__ import annotations

import unittest

from dna.decay import build_memory_states, compute_retention, forgotten_concepts_ranked
from dna.schema import ConceptDelta, DnaCommit, TurnSpec


class TestDecayModel(unittest.TestCase):
    def test_decay_decreases_with_time_and_turns(self) -> None:
        fresh = compute_retention(0.8, elapsed_seconds=0, half_life_seconds=3600, turns_elapsed=0)
        later = compute_retention(0.8, elapsed_seconds=7200, half_life_seconds=3600, turns_elapsed=0)
        far_turns = compute_retention(0.8, elapsed_seconds=0, half_life_seconds=3600, turns_elapsed=12)

        self.assertGreater(fresh, later)
        self.assertGreater(fresh, far_turns)

    def test_spaced_recall_boost_and_forgotten_ranking(self) -> None:
        t1 = TurnSpec("t1", "s1", "user", "dag", "2026-12-29T10:00:00+05:30")
        t2 = TurnSpec("t2", "s1", "user", "cache", "2026-12-29T10:05:00+05:30", "t1")
        t3 = TurnSpec("t3", "s1", "user", "dag again", "2026-12-29T12:00:00+05:30", "t2")
        turns_by_id = {"t1": t1, "t2": t2, "t3": t3}

        c1 = DnaCommit("c1", "t1", "h1", 0.0, ConceptDelta(added=["dag"]))
        c2 = DnaCommit("c2", "t2", "h2", 0.8, ConceptDelta(added=["cache"], dropped=["dag"]), "c1")
        c3 = DnaCommit(
            "c3",
            "t3",
            "h3",
            0.6,
            ConceptDelta(dormant_recalled=["dag"], dropped=["cache"]),
            "c2",
        )

        states = build_memory_states(
            [c1, c2, c3],
            turns_by_id=turns_by_id,
            now_ist="2026-12-29T14:30:00+05:30",
            half_life_seconds=3600.0,
            turn_half_life=2.0,
            forget_threshold=0.45,
        )

        self.assertEqual(states["dag"].recalls, 1)
        self.assertGreater(states["dag"].retention, states["cache"].retention)

        forgotten = forgotten_concepts_ranked(states)
        self.assertTrue(any(s.concept == "cache" for s in forgotten))


if __name__ == "__main__":
    unittest.main()