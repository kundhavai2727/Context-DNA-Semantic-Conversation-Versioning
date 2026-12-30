from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from dna.schema import DnaCommit, TurnSpec


@dataclass(frozen=True)
class ConceptMemoryState:
    """Tracks retention and recall risk for a single concept along a lineage."""

    concept: str
    retention: float          # [0.0, 1.0] estimated current recall strength
    mentions: int             # total times seen in active/recalled sets
    recalls: int              # times recalled after being dormant/forgotten
    last_commit_id: str
    last_timestamp_ist: str
    turns_since_seen: int
    is_forgotten: bool


def _parse_ist(ts: str) -> datetime:
    """Parse ISO-8601 timestamp (including IST +05:30) for elapsed-time decay."""
    normalized = ts.replace("Z", "+00:00") if ts.endswith("Z") else ts
    return datetime.fromisoformat(normalized)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def compute_retention(
    base_strength: float,
    elapsed_seconds: float,
    half_life_seconds: float = 3600.0,
    turns_elapsed: int = 0,
    turn_half_life: float = 6.0,
) -> float:
    """Hybrid time + turn-distance exponential decay in [0.0, 1.0].

    - Time decay models wall-clock forgetting across sessions (default 1h half-life).
    - Turn decay models within-thread drift when a long chat moves past a topic.
    """
    if half_life_seconds <= 0:
        raise ValueError("half_life_seconds must be > 0")
    if turn_half_life <= 0:
        raise ValueError("turn_half_life must be > 0")

    dt_sec = max(0.0, elapsed_seconds)
    dt_turns = max(0, turns_elapsed)

    time_factor = 0.5 ** (dt_sec / half_life_seconds)
    turn_factor = 0.5 ** (dt_turns / turn_half_life)
    # Geometric blend keeps both wall-clock gaps and long threads meaningful.
    combined = math.sqrt(time_factor * turn_factor)
    return _clamp01(base_strength * combined)


def build_memory_states(
    lineage: list[DnaCommit],
    turns_by_id: dict[str, TurnSpec],
    now_ist: str | None = None,
    half_life_seconds: float = 3600.0,
    turn_half_life: float = 6.0,
    forget_threshold: float = 0.35,
) -> dict[str, ConceptMemoryState]:
    """Compute ConceptMemoryState for every concept encountered in `lineage`."""
    if not lineage:
        return {}

    ref_time = _parse_ist(now_ist) if now_ist else _parse_ist(turns_by_id[lineage[-1].turn_id].timestamp_ist)
    total_commits = len(lineage)

    # Track per-concept reinforcement history.
    stats: dict[str, dict[str, object]] = {}

    for idx, commit in enumerate(lineage):
        turn = turns_by_id.get(commit.turn_id)
        ts_ist = turn.timestamp_ist if turn is not None else "1970-01-01T00:00:00+05:30"

        active_concepts: Iterable[str] = (
            list(commit.delta.added)
            + list(commit.delta.retained)
            + list(commit.delta.dormant_recalled)
        )
        recalled_set = set(commit.delta.dormant_recalled)

        for concept in active_concepts:
            if concept not in stats:
                stats[concept] = {
                    "mentions": 0,
                    "recalls": 0,
                    "strength": 0.65,
                    "last_idx": idx,
                    "last_commit_id": commit.commit_id,
                    "last_ts": ts_ist,
                }
            entry = stats[concept]
            entry["mentions"] = int(entry["mentions"]) + 1
            if concept in recalled_set:
                entry["recalls"] = int(entry["recalls"]) + 1
                # Spaced-repetition boost when a dormant concept comes back.
                entry["strength"] = min(1.0, float(entry["strength"]) + 0.25)
            else:
                entry["strength"] = min(1.0, float(entry["strength"]) + 0.12)

            entry["last_idx"] = idx
            entry["last_commit_id"] = commit.commit_id
            entry["last_ts"] = ts_ist

    states: dict[str, ConceptMemoryState] = {}
    for concept, entry in stats.items():
        last_idx = int(entry["last_idx"])
        last_ts = str(entry["last_ts"])
        elapsed_sec = (ref_time - _parse_ist(last_ts)).total_seconds()
        turns_since = (total_commits - 1) - last_idx

        retention = compute_retention(
            base_strength=float(entry["strength"]),
            elapsed_seconds=elapsed_sec,
            half_life_seconds=half_life_seconds,
            turns_elapsed=turns_since,
            turn_half_life=turn_half_life,
        )

        states[concept] = ConceptMemoryState(
            concept=concept,
            retention=round(retention, 6),
            mentions=int(entry["mentions"]),
            recalls=int(entry["recalls"]),
            last_commit_id=str(entry["last_commit_id"]),
            last_timestamp_ist=last_ts,
            turns_since_seen=turns_since,
            is_forgotten=retention < forget_threshold,
        )

    return states


def forgotten_concepts_ranked(
    states: dict[str, ConceptMemoryState],
) -> list[ConceptMemoryState]:
    """Return forgotten concepts sorted from lowest retention (most forgotten) first."""
    forgotten = [s for s in states.values() if s.is_forgotten]
    forgotten.sort(key=lambda s: (s.retention, -s.turns_since_seen, s.concept))
    return forgotten