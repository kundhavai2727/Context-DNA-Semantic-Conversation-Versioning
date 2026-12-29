from __future__ import annotations

import unittest

from dna.schema import ConceptDelta, DnaCommit, TurnSpec
from dna.store import DagError, DnaStore


class TestDnaStore(unittest.TestCase):
    def setUp(self) -> None:
        self.store = DnaStore(":memory:")

    def tearDown(self) -> None:
        self.store.close()

    def test_lineage_heads_and_session_order(self) -> None:
        t1 = TurnSpec("t1", "s1", "user", "root turn", "2026-12-29T21:20:00+05:30")
        t2 = TurnSpec("t2", "s1", "assistant", "reply turn", "2026-12-29T21:20:10+05:30", "t1")
        t3 = TurnSpec("t3", "s1", "user", "branch a", "2026-12-29T21:20:20+05:30", "t2")
        t4 = TurnSpec("t4", "s1", "user", "branch b", "2026-12-29T21:20:25+05:30", "t2")

        for t in (t1, t2, t3, t4):
            self.store.save_turn(t)

        c1 = DnaCommit("c1", "t1", "h1", 0.0, ConceptDelta(added=["dag"]))
        c2 = DnaCommit("c2", "t2", "h2", 0.2, ConceptDelta(retained=["dag"]), "c1")
        c3 = DnaCommit("c3", "t3", "h3", 0.7, ConceptDelta(added=["cache"]), "c2")
        c4 = DnaCommit("c4", "t4", "h4", 0.4, ConceptDelta(added=["sqlite"]), "c2")

        for c in (c1, c2, c3, c4):
            self.store.save_commit(c)

        lineage = [c.commit_id for c in self.store.get_lineage("c3")]
        self.assertEqual(lineage, ["c1", "c2", "c3"])

        heads = {c.commit_id for c in self.store.list_heads()}
        self.assertEqual(heads, {"c3", "c4"})

        session_rows = self.store.get_commits_by_session("s1")
        self.assertEqual([c.commit_id for c, _ in session_rows], ["c1", "c2", "c3", "c4"])
        self.assertEqual(session_rows[0][1].timestamp_ist, "2026-12-29T21:20:00+05:30")

    def test_rejects_duplicate_and_missing_parent(self) -> None:
        t1 = TurnSpec("t1", "s1", "user", "hi", "2026-12-29T21:20:00+05:30")
        self.store.save_turn(t1)

        c1 = DnaCommit("c1", "t1", "h1", 0.0, ConceptDelta())
        self.store.save_commit(c1)

        with self.assertRaises(DagError):
            self.store.save_commit(c1)

        c_orphan = DnaCommit("c2", "t1", "h2", 0.3, ConceptDelta(), "missing_parent")
        with self.assertRaises(DagError):
            self.store.save_commit(c_orphan)

    def test_rejects_missing_turn(self) -> None:
        c_no_turn = DnaCommit("c1", "nonexistent_turn", "h1", 0.0, ConceptDelta())
        with self.assertRaises(DagError):
            self.store.save_commit(c_no_turn)


if __name__ == "__main__":
    unittest.main()