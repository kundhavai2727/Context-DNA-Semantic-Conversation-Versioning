# Context DNA — Hour 3 Collaborator README

> **Sprint:** 8-Hour SWE-ML & GSoC Build Sprint  
> **Current Block:** Hour 3 of 8 — Deterministic Semantic Encoder & Content-Addressed Cache  
> **Goal:** Convert turn text into normalized semantic vectors and deterministic content hashes while caching computed vectors so identical turns never run twice—all with zero heavy model downloads.

---

## 1. Aim of Hour 3

Before we can measure semantic drift in Hour 4, we need a fast, predictable way to turn raw conversation text into numbers (vectors) and stable fingerprints (`content_hash`):
1. Build a **pluggable encoder interface** (`SemanticEncoder`) so we can run locally with zero external APIs or heavyweight neural models today, and swap in sentence-transformers or API embeddings later without changing downstream code.
2. Implement a **deterministic local encoder** (`HashedNgramEncoder`) using normalized word + character n-gram hashing and L2 normalization—fast enough to run in milliseconds on modest hardware while capturing lexical and morphological overlap.
3. Add a **content-addressed vector cache** (`VectorCache` backed by SQLite or disk/memory) keyed by `(encoder_id, content_hash)` so replaying a conversation or re-evaluating branches hits the cache with zero duplicate compute.
4. Provide **vector math helpers** (`cosine_similarity`, `cosine_distance`) clamped cleanly to `[0.0, 1.0]` for Hour 4's drift engine.

**Non-goals for Hour 3:** Do not compute `ConceptDelta`, pivot thresholds, forgetting curves, or CLI commands yet.

---

## 2. Expected Outcomes (Definition of Done)

By the end of Minute 60, the repository must have:
- [ ] `dna/encoder.py` implemented with `compute_content_hash()`, `SemanticEncoder` protocol/base class, `HashedNgramEncoder`, `CachedEncoder`, and `cosine_distance()`.
- [ ] SQLite `embedding_cache` table (either in `DnaStore` or dedicated cache store) persisting cached vectors by `(encoder_id, content_hash)`.
- [ ] `tests/test_encoder.py` verifying:
  - Identical normalized texts produce identical `content_hash` and vectors.
  - Related texts have smaller `cosine_distance` than unrelated texts.
  - Second encoding of the same text hits the cache (`cache_hits == 1`, underlying encoder invoked once).
- [ ] All existing Hour 1 and Hour 2 tests remain green.

---

## 3. 60-Minute Roadmap & Execution Plan

| Time Window | Stage | Focus | Deliverable |
| :--- | :--- | :--- | :--- |
| **00–15 min** | **Hashing & Normalization** | Fingerprinting | `normalize_text()` + SHA-256 `compute_content_hash()` |
| **15–35 min** | **Deterministic Encoder** | Vector math | `HashedNgramEncoder` (L2-normalized) + `cosine_similarity` / `cosine_distance` |
| **35–50 min** | **Content-Addressed Cache** | Performance | `CachedEncoder` with SQLite persistence & hit/miss counters |
| **50–60 min** | **Verification & Commit** | QA | `tests/test_encoder.py` passing + atomic Hour 3 commit |

---

## 4. Collaborator Instructions

### Step 1: Text Normalization & Content Hashing (Minutes 00–15)
In `dna/encoder.py`:
- `normalize_text(text: str) -> str`: Lowercase, collapse repeated whitespace, and strip leading/trailing spaces so minor formatting noise does not invalidate cache entries.
- `compute_content_hash(text: str) -> str`: Compute a deterministic SHA-256 hex digest of `normalize_text(text)`. This also populates `DnaCommit.content_hash`.

### Step 2: Build `HashedNgramEncoder` & Distance Math (Minutes 15–35)
Implement a lightweight, zero-dependency encoder with fixed dimension `dim: int = 256`:
- Tokenize normalized text into unigrams (`"dag"`), bigrams (`"dag_commit"`), and 3-char subword trigrams (`"com"`, `"omm"`, `"mmi"`, `"mit"`) so partial word matches (like `"commit"` vs. `"commits"`) still share vector components.
- Hash each feature deterministically (using `hashlib.blake2b`, **never** Python's randomized built-in `hash()`) into bucket `idx = digest % dim` with a deterministic sign (`+1.0` or `-1.0`) to reduce collisions.
- L2-normalize the resulting `list[float]` to unit length (`norm == 1.0`).
- Implement `cosine_similarity(a, b)` and `cosine_distance(a, b) = 1.0 - cosine_similarity(a, b)` clamped to `[0.0, 1.0]`.

### Step 3: Wrap with `CachedEncoder` (Minutes 35–50)
Create `CachedEncoder(encoder, db_path=":memory:")`:
- Create table `embedding_cache (encoder_id TEXT, content_hash TEXT, dim INTEGER, vector_json TEXT, created_ist TEXT, PRIMARY KEY (encoder_id, content_hash))`.
- On `encode(text)`:
  1. Compute `h = compute_content_hash(text)`.
  2. Look up `(encoder.encoder_id, h)` in SQLite.
  3. On hit: increment `self.hits`, deserialize `vector_json`, and return immediately.
  4. On miss: increment `self.misses`, call `encoder.encode(text)`, store JSON vector with IST timestamp, and return.

### Step 4: Test & Lock Hour 3 (Minutes 50–60)
Run all tests across `tests/` and `fixtures/`:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```
Commit with: `feat(encoder): add deterministic ngram encoder and content-addressed vector cache`.

## 5. Coordination & Review Norms
- **Never use Python's `hash()` for persistence**: `PYTHONHASHSEED` changes on every run, which would corrupt cached vectors across sessions. Always use `hashlib` (`sha256` or `blake2b`).
- **Keep `encoder_id` in the cache key**: If we upgrade from `hashed-ngram-v1` to an neural embedding model later, old vectors will never collide with new ones.
- **Zero network dependency in tests**: All Hour 3 unit tests must run offline in under 1 second.