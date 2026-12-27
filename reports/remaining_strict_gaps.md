# MedBench Audit — Remaining `validate --strict` Gaps (2026-12-27)

> Auto-generated from `uv run python -m engine.cli validate --strict`.
> **Engine Version:** `4.1.0` · **Registry Tree SHA-256:** `998fd72384ccf28f95393236b84cd4b684d56c4e3cd1c63e32585f9ecc53e302`
> **Registry Counts:** `41` active benchmarks (`25` backlog) · `114` models · `684` score records (`659` canonical pairs) · `0` duplicate score rows.
> **Total remaining strict gaps:** `0` (`0` `needs_verification` · `0` `TODO_VERIFY`).

## Summary by Group

| Group | Remaining Paths | Status |
|---|---:|---|
| `benchmarks` (non-saturation metadata, axes, citations, timeline) | **0** | Verified (0 gaps) |
| `models` (114 active models) | **0** | Verified (0 gaps) |
| `saturation` (`saturation.*` status & SOTA trajectory points) | **0** | Verified (0 gaps) |
| `scores` / `discrepancies` | **0** | Verified (0 gaps) |
| **Total** | **0** | `VERIFIED` (`validate --strict` passes) |

## 1. `benchmarks` (Non-Saturation) — 0 Paths

- [x] All 41 active benchmark metadata, 246 axis rubrics, 41 citations, and timelines verified (0 remaining paths).
## 2. `models` (and `scores` / `discrepancies`) — 0 Paths

- [x] All 114 active flagship models in `registry/models/*.yaml` are verified (**0** remaining paths).
- [x] `registry/scores/*.yaml` and `registry/discrepancies/*.yaml` have **0** remaining strict gaps.

## 3. `saturation` (`saturation.*`) — 0 Paths

- [x] All benchmark saturation blocks and SOTA trajectory points are verified (0 remaining paths).
