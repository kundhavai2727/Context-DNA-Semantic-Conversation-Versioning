# Context DNA — Hour 2 Collaborator README

> **Sprint:** 8-Hour SWE-ML & GSoC Build Sprint  
> **Current Block:** Hour 2 of 8 — SQLite DAG Store & Lineage Invariants  
> **Goal:** Persist `TurnSpec` and `DnaCommit` records in SQLite while enforcing parent existence, acyclicity (DAG rules), and deterministic lineage replay.

---

## 1. Aim of Hour 2

Move from in-memory dataclasses to durable, queryable storage:
1. Store turns and commits in a local SQLite database (`data/context_dna.db`, gitignored) using Python's built-in `sqlite3`.
2. Enforce DAG invariants on write: no duplicate `commit_id`, no self-loops, no missing `parent_commit_id` (except root), and no ancestor cycles.
3. Support deterministic replay (`get_lineage(commit_id)`) so Hour 4's diff engine can walk history from root to head.

**Non-goals for Hour 2:** Do not compute embeddings, cosine drift scores, forgetting curves, or CLI subcommands yet.

---

## 2. Expected Outcomes (Definition of Done)

By the end of Minute 60, the repository must have:
- [ ] `dna/store.py` implementing `DnaStore` with `save_turn()`, `save_commit()`, `get_commit()`, `get_lineage()`, and `list_heads()`.
- [ ] Custom `DagError` (or `ValueError` subclass) raised on orphan parents, duplicates, or cycles.
- [ ] `tests/test_store.py` passing with in-memory (`:memory:`) SQLite tests.
- [ ] Replay of `fixtures/conv_01_pivot/turns.jsonl` into `DnaStore` completes cleanly with exact parent ordering.

---

## 3. 60-Minute Roadmap & Execution Plan

| Time Window | Stage | Focus | Deliverable |
| :--- | :--- | :--- | :--- |
| **00–15 min** | **Schema & Connection** | Storage setup | SQLite tables (`turns`, `commits`), WAL/foreign-key pragmas |
| **15–35 min** | **DAG Guardrails** | Core engine | Parent existence check + ancestor-walk cycle detector |
| **35–55 min** | **Persistence & Replay** | Store API | `save_turn`, `save_commit`, `get_lineage`, `list_heads` |
| **55–60 min** | **Verification** | Tests & commit | `tests/test_store.py` green + atomic Hour 2 commit |

---

## 4. Collaborator Instructions

### Step 1: Design the SQLite Tables (Minutes 00–15)
In `dna/store.py`, create two tables inside a transaction:
- `turns`: `turn_id TEXT PRIMARY KEY`, `session_id TEXT`, `role TEXT`, `text TEXT`, `timestamp_utc TEXT`, `parent_turn_id TEXT`.
- `commits`: `commit_id TEXT PRIMARY KEY`, `parent_commit_id TEXT`, `turn_id TEXT NOT NULL`, `content_hash TEXT NOT NULL`, `drift_score REAL NOT NULL`, `delta_json TEXT NOT NULL`, `created_seq INTEGER NOT NULL`.

Keep `data/*.db` in `.gitignore` so local state never pollutes commits.

### Step 2: Implement Cycle & Parent Checks (Minutes 15–35)
Before inserting a `DnaCommit`:
1. Reject if `commit_id` already exists.
2. If `parent_commit_id is not None`, verify `parent_commit_id` exists in `commits`.
3. Walk ancestors from `parent_commit_id` up to root using a `visited` set; if `commit_id` is encountered, abort the transaction.

### Step 3: Implement Replay & Head Queries (Minutes 35–55)
- `get_lineage(commit_id)`: Walk `parent_commit_id` pointers backward, reverse the list, and return `[root, ..., commit_id]`.
- `list_heads()`: Return commits whose `commit_id` is not referenced as any other commit's `parent_commit_id`.
- `get_commits_by_session(session_id)`: Join `commits` with `turns` to return ordered session history.

### Step 4: Test & Lock Hour 2 (Minutes 55–60)
Run your store tests using an in-memory database so tests stay fast and isolated:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```
Commit with: `feat(store): add SQLite DAG persistence and cycle validation`.

## 5. Coordination & Review Norms
- **Transactional writes**: Wrap multi-step checks and inserts in with `self._conn:` so partial commits never leak.
- **No raw SQL strings in callers**: Keep all SQL encapsulated inside `DnaStore`.
- **Reproducible tests**: Always use `:memory:` or `tmp_path / TemporaryDirectory` in unit tests.