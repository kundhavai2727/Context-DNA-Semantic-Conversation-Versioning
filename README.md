# Context DNA — Hour 1 Collaborator README

> **Sprint:** 8-Hour SWE-ML & GSoC Build Sprint  
> **Current Block:** Hour 1 of 8 — Repo, Schema & Seed Fixture Contract  
> **Goal:** Lock a typed repository layout, immutable DNA commit contracts, and one deterministic seed fixture before writing storage, embeddings, or drift logic.

---

## 1. Aim of Hour 1

Eliminate ambiguity across solo or future collaborator work by establishing:
1. A clean, predictable directory layout under `Context-DNA-Semantic-Conversation-Versioning/`.
2. Typed dataclasses (`TurnSpec`, `ConceptDelta`, `DnaCommit`, `DriftReport`) with explicit serialization helpers.
3. One self-contained seed fixture (`fixtures/conv_01_pivot/`) containing an ordered transcript, a baseline-drift expectation, and a forgotten-concept check.
4. An append-only audit log (`logs/commits.jsonl`) ready to record snapshots without overwriting prior history.

**Non-goals for Hour 1:** Do not implement SQLite DAG queries, embedding models, cosine/drift thresholds, decay curves, or CLI commands yet.

---

## 2. Expected Outcomes (Definition of Done)

By the end of Minute 60, the repository must have:
- [ ] Directory tree created under `Context-DNA-Semantic-Conversation-Versioning/`.
- [ ] `dna/schema.py` implemented with JSON-serializable dataclasses and `to_dict()` / `from_dict()` helpers.
- [ ] `fixtures/conv_01_pivot/` containing `turns.jsonl`, `expected_baseline.json`, and `test_contracts.py`.
- [ ] Baseline contract check passing against `dna/schema.py` (verifying parent-pointer rules and fixture parsing).
- [ ] `logs/commits.jsonl` initialized (empty or containing one schema-verified seed record).

---

## 3. 60-Minute Roadmap & Execution Plan

| Time Window | Stage | Focus | Deliverable |
| :--- | :--- | :--- | :--- |
| **00–15 min** | **Scaffold & Hygiene** | Repo setup | Directory tree, `.gitignore`, `cli.py` stub, `logs/commits.jsonl` |
| **15–35 min** | **Data Contract** | Core engine | `dna/schema.py` (`TurnSpec`, `ConceptDelta`, `DnaCommit`, `DriftReport`) |
| **35–55 min** | **Seed Fixture** | Benchmark/QA | `fixtures/conv_01_pivot/{turns.jsonl, expected_baseline.json, test_contracts.py}` |
| **55–60 min** | **Contract Check** | Verification | Recorded pass/fail output + handoff note for Hour 2 DAG store |

---

## 4. Collaborator Instructions

### Step 1: Scaffold the Repository (Minutes 00–15)
Create the following layout from your repo root:

```text
Context-DNA-Semantic-Conversation-Versioning/
├── README.md
├── .gitignore
├── cli.py                        # Stub entrypoint for Hour 2+
├── dna/
│   ├── __init__.py
│   ├── schema.py                 # Typed contracts (Hour 1)
│   ├── store.py                  # DAG persistence & cycle checks (Hour 2)
│   ├── encoder.py                # Cached semantic embeddings (Hour 3)
│   ├── diff.py                   # Drift & concept deltas (Hour 4)
│   ├── decay.py                  # Mastery & forgetting curve (Hour 5)
│   └── recall.py                 # Evolution-aware retrieval (Hour 6)
├── fixtures/
│   └── conv_01_pivot/
│       ├── turns.jsonl
│       ├── expected_baseline.json
│       └── test_contracts.py
└── logs/
    └── commits.jsonl
  ```
Add standard `Python/artifact` entries to `.gitignore` (`__pycache__/`, `*.pyc`, `.pytest_cache/`, `*.db`, `.env`). Keep `logs/commits.jsonl` tracked only for small fixture baselines; ignore large local run logs.

### Step 2: Implement the Schema Contract (Minutes 15–35)
In `dna/schema.py`, define typed `dataclasses` with `to_dict()` and `from_dict()` helpers so downstream modules never pass raw dicts:
- `TurnSpec`: `turn_id`, `session_id`, `role` (`user`, `assistant`, `system`), `text`, `timestamp_utc`, `parent_turn_id` (optional).
- `ConceptDelta`: `added`, `retained`, `dropped`, `dormant_recalled`.
- `DnaCommit`: `commit_id`, `parent_commit_id` (optional for root), `turn_id`, `content_hash`, `drift_score` (`0.0`–`1.0`), `delta` (`ConceptDelta`).
- `DriftReport`: `commit_id`, `window_size`, `mean_drift`, `is_pivot`, `forgotten_concepts`.
  
**Rule for collaborators**: Lock field names in `dna/schema.py` before writing `store.py` or `diff.py`.

### Step 3: Author the Seed Fixture (Minutes 35–55)
Create `fixtures/conv_01_pivot/` around a 6-turn conversation that starts on one topic, introduces a concept, drifts to a second topic, and later brings back the first concept:
- `turns.jsonl`: Ordered turns with deterministic `turn_id` values and no external API calls.
- `expected_baseline.json`: Expected `commit_count`, `root/leaf` IDs, and which turn represents the main topic pivot.
- `test_contracts.py`: Unit checks validating round-trip JSON serialization and rejecting self-parent loops.
  
**Rule for collaborators**: Keep fixtures offline, deterministic, and small enough to inspect in one screen.

### Step 4: Baseline Sanity Check & Handoff (Minutes 55–60)
Run your contract tests manually before starting Hour 2. Record:
- Python version and OS.
- Exact test counts (passed/failed).
- Any edge case in `parent_commit_id` or `drift_score` bounds to resolve before building `store.py`.

## 5. Coordination & Review Norms
- **Scoped commits**: One module or fixture per commit (`chore(schema): add Hour 1 DNA contracts`).
- **No silent contract drift**: Document any schema rename in the commit message and update `expected_baseline.json` in the same PR/commit.
- **Evidence over intuition**: Attach failing assertion names and exit codes when reporting fixture mismatches.
---

## Key Concepts Check Before Hour 2

Notice the one subtle difference from a code-patch harness: in **Context DNA**, the "failing baseline" in Hour 1 is not a broken compiler—it is **schema + fixture readiness** (`turns.jsonl` loads cleanly, `DnaCommit` round-trips, and invalid parent links are caught).

<ElicitationsGroup message="Pick how you want to execute Hour 1 next:">
  <Elicitation label="Write dna/schema.py and test_contracts.py" query="Write the complete Python code for dna/schema.py and fixtures/conv_01_pivot/test_contracts.py for Hour 1 of Context DNA."/>
  <Elicitation label="Generate the conv_01_pivot fixture files" query="Generate a realistic 6-turn turns.jsonl and expected_baseline.json for fixtures/conv_01_pivot/ showing topic evolution, drift, and a forgotten concept."/>
  <Elicitation label="Add .gitignore and cli.py Hour 1 stub" query="Create the .gitignore and minimal cli.py stub for Context-DNA-Semantic-Conversation-Versioning."/>
</ElicitationsGroup>
