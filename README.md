# Context DNA — Hour 4 Collaborator README

> **Sprint:** 8-Hour SWE-ML & GSoC Build Sprint  
> **Current Block:** Hour 4 of 8 — Semantic Diff Engine, Concept Deltas & Pivot Detection  
> **Goal:** Compare each new turn against its parent commit to compute a bounded `drift_score`, extract `ConceptDelta` (`added`, `retained`, `dropped`, `dormant_recalled`), and emit a `DriftReport` that distinguishes harmless rephrasing from true topic pivots.

---

## 1. Aim of Hour 4

With storage (`dna/store.py`) and deterministic embeddings (`dna/encoder.py`) locked in, Hour 4 builds the analytical core of **Context DNA** (`dna/diff.py`):
1. **Concept extraction (`extract_concepts`):** Distill each turn into clean, deduplicated domain terms (filtering stopwords and short noise tokens) so we can track what ideas are active in every commit.
2. **Semantic diffing (`compute_commit`):** Given a new `TurnSpec` and its parent lineage, compute:
   - `drift_score` (`0.0` for root; cosine distance between current turn vector and parent turn vector, optionally blended with concept Jaccard shift).
   - `ConceptDelta`:
     - `added`: concepts in current turn not present in parent.
     - `retained`: concepts shared with parent.
     - `dropped`: concepts in parent absent from current turn.
     - `dormant_recalled`: concepts absent from the parent (and recent `dormancy_gap` commits) that appeared earlier in the ancestor lineage.
3. **Rolling drift & pivot reporting (`build_drift_report`):** Summarize a trailing window (`window_size`) of commits to compute `mean_drift`, flag `is_pivot` when `drift_score >= pivot_threshold`, and list `forgotten_concepts` (concepts dropped earlier in the lineage that have not yet returned).

**Non-goals for Hour 4:** Do not implement exponential half-life mastery scores (Hour 5), cross-session semantic search (Hour 6), or CLI commands yet.

---

## 2. Expected Outcomes (Definition of Done)

By the end of Minute 60, the repository must have:
- [ ] `dna/diff.py` implemented with `extract_concepts()`, `diff_turns()`, `build_commit()`, and `build_drift_report()`.
- [ ] `tests/test_diff.py` passing with deterministic offline assertions covering:
  - Root commit behavior (`drift_score == 0.0`, all extracted concepts in `added`).
  - Paraphrase vs. topic pivot (`conv_01_pivot` flags `t3` as a pivot and catches `t5` recalling earlier lineage concepts).
  - `DriftReport` window averaging and `forgotten_concepts` tracking.
- [ ] Full test suite (`fixtures/` + `tests/`) green with zero warnings or external network calls.

---

## 3. 60-Minute Roadmap & Execution Plan

| Time Window | Stage | Focus | Deliverable |
| :--- | :--- | :--- | :--- |
| **00–15 min** | **Concept Tokenizer** | Signal extraction | `extract_concepts()` with stopword filtering & canonicalization |
| **15–35 min** | **Delta & Drift Math** | Core diff engine | `compute_concept_delta()` + `compute_drift_score()` + `build_commit()` |
| **35–50 min** | **Pivot & Window Report** | Lineage analysis | `build_drift_report()` (`mean_drift`, `is_pivot`, `forgotten_concepts`) |
| **50–60 min** | **Fixture Replay & Commit** | Verification | `tests/test_diff.py` green against `conv_01_pivot` + Hour 4 commit |

---

## 4. Collaborator Instructions

### Step 1: Implement Deterministic Concept Extraction (Minutes 00–15)
In `dna/diff.py`:
- Extract lowercase alphanumeric/underscore tokens (`[a-z0-9_]+`) of length `>= 3`.
- Filter a small, deterministic set of English conversational stopwords (`"the"`, `"and"`, `"for"`, `"with"`, `"that"`, `"this"`, `"how"`, `"what"`, `"should"`, `"need"`, etc.) so `ConceptDelta` tracks meaningful terms (`"dag"`, `"lru"`, `"cache"`, `"parent_turn_id"`, `"lineage"`) rather than filler words.
- Return a sorted list of unique concepts so `ConceptDelta` outputs are 100% deterministic.

### Step 2: Build `ConceptDelta` & `build_commit()` (Minutes 15–35)
Given `turn: TurnSpec`, `parent_commit: DnaCommit | None`, `parent_turn: TurnSpec | None`, `ancestor_commits: list[DnaCommit]`, and an `encoder: SemanticEncoder`:
- **Root commit (`parent_commit is None`):**
  - `drift_score = 0.0`
  - `delta = ConceptDelta(added=current_concepts, retained=[], dropped=[], dormant_recalled=[])`
- **Child commit (`parent_commit is not None`):**
  - Compute `drift_score = cosine_distance(encoder.encode(parent_turn.text), encoder.encode(turn.text))`.
  - Compute `parent_concepts` from `parent_turn.text` (or reconstruct from `parent_commit.delta.added + parent_commit.delta.retained`).
  - Partition concepts:
    - `retained = sorted(current_set & parent_set)`
    - `dropped = sorted(parent_set - current_set)`
    - `newly_introduced = current_set - parent_set`
    - `dormant_recalled = sorted(newly_introduced & earlier_ancestor_concepts)` (where `earlier_ancestor_concepts` excludes `parent_set`)
    - `added = sorted(newly_introduced - set(dormant_recalled))`
- Generate a deterministic `commit_id` (e.g., `f"c_{turn.turn_id}"` or short SHA-256 prefix of `turn.turn_id + content_hash`) and return a validated `DnaCommit`.

### Step 3: Implement `build_drift_report()` (Minutes 35–50)
Given `lineage: list[DnaCommit]`, `window_size: int = 3`, and `pivot_threshold: float = 0.55`:
- Slice the trailing `window = lineage[-window_size:]`.
- Compute `mean_drift = round(sum(c.drift_score for c in window) / len(window), 4)`.
- Set `is_pivot = lineage[-1].drift_score >= pivot_threshold`.
- Compute `forgotten_concepts`: concepts that were `dropped` in earlier commits of `lineage` and are **not** currently active (`added | retained | dormant_recalled`) in `lineage[-1]`.
- Return `DriftReport(commit_id=lineage[-1].commit_id, window_size=len(window), mean_drift=mean_drift, is_pivot=is_pivot, forgotten_concepts=forgotten_concepts)`.

### Step 4: Replay `conv_01_pivot` & Lock Hour 4 (Minutes 50–60)
Run all tests across `tests/` and `fixtures/`:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
python -m unittest discover -s fixtures/conv_01_pivot -p "test_*.py" -v
```
Commit with: `feat(diff): add semantic drift engine, concept deltas, and pivot reporting`.

## 5. Coordination & Review Norms
- **Pure functions first**: Keep `diff.py` stateless—pass in `TurnSpec`, `DnaCommit` lineage, and `SemanticEncoder` rather than opening SQLite connections inside `diff.py`.
- **Bounded floats**: Always clamp `drift_score` and `mean_drift` to `[0.0, 1.0]` so `DnaCommit` and `DriftReport` `__post_init__` checks never fail on floating-point rounding (`1.0000000000000002`).
- **Verify against `expected_baseline.json`**: Confirm `t3` triggers `is_pivot == True` on `conv_01_pivot` before moving to Hour 5's decay curve.