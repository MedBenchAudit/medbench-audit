# MedBench Audit — Remaining `validate --strict` Gaps (2026-12-20)

> Auto-generated from `uv run python -m engine.cli validate --strict`.
> **Engine Version:** `3.0.0-rc.1` · **Registry Tree SHA-256:** `7a4cfacab2440839c6271353966e4bd7c97f822d6246a1f85dcaf82c27cf093e`
> **Registry Counts:** `38` active benchmarks (`26` backlog) · `112` models · `528` score records (`514` canonical pairs) · `0` duplicate score rows.
> **Total remaining strict gaps:** `0` (`0` `needs_verification` · `0` `TODO_VERIFY`).

## Summary by Group

| Group | Remaining Paths | Status |
|---|---:|---|
| `benchmarks` (non-saturation metadata, axes, citations, timeline) | **0** | Verified (0 gaps) |
| `models` (112 active models) | **0** | Verified (0 gaps) |
| `saturation` (`saturation.*` status & SOTA trajectory points) | **0** | Verified (0 gaps) |
| `scores` / `discrepancies` | **0** | Verified (0 gaps) |
| **Total** | **0** | `VERIFIED` (`validate --strict` passes) |

## 1. `benchmarks` (Non-Saturation) — 0 Paths

- [x] All 38 active benchmark metadata, 228 axis rubrics, 38 citations, and timelines verified (0 remaining paths).
## 2. `models` (and `scores` / `discrepancies`) — 0 Paths

- [x] All 112 active flagship models in `registry/models/*.yaml` are verified (**0** remaining paths).
- [x] `registry/scores/*.yaml` and `registry/discrepancies/*.yaml` have **0** remaining strict gaps.

## 3. `saturation` (`saturation.*`) — 0 Paths

- [x] All benchmark saturation blocks and SOTA trajectory points are verified (0 remaining paths).
