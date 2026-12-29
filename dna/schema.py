from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Role = Literal["user", "assistant", "system"]

@dataclass(frozen=True)
class TurnSpec:
    turn_id: str
    session_id: str
    role: Role
    text: str
    timestamp_ist: str
    parent_turn_id: str | None = None

    def __post_init__(self) -> None:
        if not self.turn_id.strip():
            raise ValueError("turn_id must be non-empty")
        if not self.text.strip():
            raise ValueError("text must be non-empty")
        if self.parent_turn_id == self.turn_id:
            raise ValueError("turn cannot be its own parent")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TurnSpec:
        return cls(
            turn_id=data["turn_id"],
            session_id=data["session_id"],
            role=data["role"],
            text=data["text"],
            timestamp_ist=data["timestamp_ist"],
            parent_turn_id=data.get("parent_turn_id"),
        )

@dataclass(frozen=True)
class ConceptDelta:
    added: list[str] = field(default_factory=list)
    retained: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    dormant_recalled: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ConceptDelta:
        return cls(
            added=list(data.get("added", [])),
            retained=list(data.get("retained", [])),
            dropped=list(data.get("dropped", [])),
            dormant_recalled=list(data.get("dormant_recalled", [])),
        )

@dataclass(frozen=True)
class DnaCommit:
    commit_id: str
    turn_id: str
    content_hash: str
    drift_score: float
    delta: ConceptDelta
    parent_commit_id: str | None=None

    def __post_init__(self) -> None:
        if not (0.0 <= self.drift_score <= 1.0):
            raise ValueError("drift_score must be between 0.0 and 1.0")
        if self.parent_commit_id is not None and self.parent_commit_id == self.commit_id:
            raise ValueError("commit cannot be its own parent")

    def to_dict(self) -> dict[str, Any]:
        return {
            "commit_id": self.commit_id,
            "parent_commit_id": self.parent_commit_id,
            "turn_id": self.turn_id,
            "content_hash": self.content_hash,
            "drift_score": self.drift_score,
            "delta": self.delta.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DnaCommit:
        raw_delta = data.get("delta", {})
        delta = raw_delta if isinstance(raw_delta, ConceptDelta) else ConceptDelta.from_dict(raw_delta)
        return cls(
            commit_id=data["commit_id"],
            parent_commit_id=data.get("parent_commit_id"),
            turn_id=data["turn_id"],
            content_hash=data["content_hash"],
            drift_score=float(data["drift_score"]),
            delta=delta,
        )

@dataclass(frozen=True)
class DriftReport:
    commit_id: str
    window_size: int
    mean_drift: float
    is_pivot: bool
    forgotten_concepts: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.window_size < 1:
            raise ValueError("window_size must be >= 1")
        if not (0.0 <= self.mean_drift <= 1.0):
            raise ValueError("mean_drift must be between 0.0 and 1.0")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DriftReport:
        return cls(
            commit_id=data["commit_id"],
            window_size=int(data["window_size"]),
            mean_drift=float(data["mean_drift"]),
            is_pivot=bool(data["is_pivot"]),
            forgotten_concepts=list(data.get("forgotten_concepts", [])),
        )