from __future__ import annotations

import hashlib
import re
from typing import Iterable

from dna.encoder import SemanticEncoder, compute_content_hash, cosine_distance
from dna.schema import ConceptDelta, DnaCommit, DriftReport, TurnSpec

_TOKEN_RE = re.compile(r"[a-z0-9_]+")

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "but",
        "by",
        "can",
        "did",
        "do",
        "does",
        "for",
        "from",
        "get",
        "got",
        "had",
        "has",
        "have",
        "how",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "just",
        "like",
        "may",
        "might",
        "more",
        "most",
        "must",
        "need",
        "no",
        "not",
        "of",
        "on",
        "or",
        "our",
        "out",
        "over",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "to",
        "too",
        "up",
        "use",
        "used",
        "using",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "would",
        "your",
    }
)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def extract_concepts(text: str, min_len: int = 3) -> list[str]:
    """Extract deterministic, deduplicated domain concepts from turn text."""
    tokens = _TOKEN_RE.findall(text.lower())
    concepts = {
        tok
        for tok in tokens
        if (len(tok) >= min_len or "_" in tok) and tok not in _STOPWORDS
    }
    return sorted(concepts)


def compute_concept_delta(
    current_concepts: Iterable[str],
    parent_concepts: Iterable[str],
    earlier_ancestor_concepts: Iterable[str] = (),
) -> ConceptDelta:
    """Partition concepts relative to parent and earlier DAG ancestors."""
    curr = set(current_concepts)
    parent = set(parent_concepts)
    earlier = set(earlier_ancestor_concepts) - parent

    retained = sorted(curr & parent)
    dropped = sorted(parent - curr)
    newly_introduced = curr - parent

    dormant_recalled = sorted(newly_introduced & earlier)
    added = sorted(newly_introduced - set(dormant_recalled))

    return ConceptDelta(
        added=added,
        retained=retained,
        dropped=dropped,
        dormant_recalled=dormant_recalled,
    )


def make_commit_id(turn: TurnSpec, content_hash: str) -> str:
    """Deterministic commit ID derived from turn_id and normalized content hash."""
    raw = f"{turn.turn_id}:{content_hash}".encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()[:12]
    return f"c_{turn.turn_id}_{digest}"


def build_commit(
    turn: TurnSpec,
    encoder: SemanticEncoder,
    parent_commit: DnaCommit | None = None,
    parent_turn: TurnSpec | None = None,
    ancestor_commits: list[DnaCommit] | None = None,
    ancestor_turns_by_id: dict[str, TurnSpec] | None = None,
    commit_id: str | None = None,
) -> DnaCommit:
    """Build a DnaCommit for `turn` by comparing against its parent and DAG lineage."""
    content_hash = compute_content_hash(turn.text)
    cid = commit_id or make_commit_id(turn, content_hash)
    current_concepts = extract_concepts(turn.text)

    if parent_commit is None:
        return DnaCommit(
            commit_id=cid,
            parent_commit_id=None,
            turn_id=turn.turn_id,
            content_hash=content_hash,
            drift_score=0.0,
            delta=ConceptDelta(
                added=current_concepts,
                retained=[],
                dropped=[],
                dormant_recalled=[],
            ),
        )

    if parent_turn is None:
        raise ValueError("parent_turn is required when parent_commit is provided")

    vec_parent = encoder.encode(parent_turn.text)
    vec_curr = encoder.encode(turn.text)
    semantic_dist = cosine_distance(vec_parent, vec_curr)

    parent_concepts = extract_concepts(parent_turn.text)

    ancestors = ancestor_commits or []
    turns_map = ancestor_turns_by_id or {}
    earlier_concepts: set[str] = set()
    for anc in ancestors:
        if anc.commit_id == parent_commit.commit_id:
            continue
        anc_turn = turns_map.get(anc.turn_id)
        if anc_turn is not None:
            earlier_concepts.update(extract_concepts(anc_turn.text))
        earlier_concepts.update(anc.delta.added)
        earlier_concepts.update(anc.delta.retained)
        earlier_concepts.update(anc.delta.dormant_recalled)

    delta = compute_concept_delta(
        current_concepts=current_concepts,
        parent_concepts=parent_concepts,
        earlier_ancestor_concepts=earlier_concepts,
    )

    # Blend semantic vector distance with concept-set shift so lexical pivots stay crisp.
    union_size = len(set(current_concepts) | set(parent_concepts))
    concept_shift = (
        (len(delta.added) + len(delta.dormant_recalled) + len(delta.dropped)) / union_size
        if union_size > 0
        else 0.0
    )
    drift_score = _clamp01(0.65 * semantic_dist + 0.35 * concept_shift)

    return DnaCommit(
        commit_id=cid,
        parent_commit_id=parent_commit.commit_id,
        turn_id=turn.turn_id,
        content_hash=content_hash,
        drift_score=round(drift_score, 6),
        delta=delta,
    )


def build_drift_report(
    lineage: list[DnaCommit],
    window_size: int = 3,
    pivot_threshold: float = 0.55,
) -> DriftReport:
    """Compute rolling drift, pivot flag, and forgotten concepts across a lineage."""
    if not lineage:
        raise ValueError("lineage must contain at least one commit")
    if window_size < 1:
        raise ValueError("window_size must be >= 1")

    window = lineage[-window_size:]
    mean_drift = _clamp01(sum(c.drift_score for c in window) / len(window))
    latest = lineage[-1]
    is_pivot = latest.drift_score >= pivot_threshold

    active_concepts: set[str] = set()
    dropped_history: set[str] = set()
    for commit in lineage:
        dropped_history.update(commit.delta.dropped)

    active_concepts.update(latest.delta.added)
    active_concepts.update(latest.delta.retained)
    active_concepts.update(latest.delta.dormant_recalled)

    forgotten_concepts = sorted(dropped_history - active_concepts)

    return DriftReport(
        commit_id=latest.commit_id,
        window_size=len(window),
        mean_drift=round(mean_drift, 6),
        is_pivot=is_pivot,
        forgotten_concepts=forgotten_concepts,
    )