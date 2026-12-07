# MedBench Audit — Remaining `validate --strict` Gaps (2026-12-07)

> Generated from `uv run python -m engine.cli validate --strict`.
> **Total remaining strict gaps:** `0` (`0` `needs_verification` · `0` `TODO_VERIFY`).

## Summary by Group

| Group | Remaining Paths | Status |
|---|---:|---|
| `benchmarks` (non-saturation metadata, axes, citations, timeline) | **0** | Verified (0 gaps) |
| `models` (22 active models) | **0** | Verified (0 gaps) |
| `saturation` (`saturation.*` status & SOTA trajectory points) | **0** | Verified (0 gaps) |
| `scores` / `discrepancies` | **0** | Verified (0 gaps) |
| **Total** | **0** | `VERIFIED` (`validate --strict` passes) |

## 1. `benchmarks` (Non-Saturation) — 0 Paths

- [x] All 17 active benchmark metadata, 102 axis rubrics, 17 citations, and timelines verified (0 remaining paths).
## 2. `models` (and `scores` / `discrepancies`) — 0 Paths

- [x] All 22 active flagship models in `registry/models/*.yaml` are verified (**0** remaining paths).
- [x] `registry/scores/*.yaml` and `registry/discrepancies/*.yaml` have **0** remaining strict gaps.

## 3. `saturation` (`saturation.*`) — 0 Paths

- [x] All benchmark saturation blocks and SOTA trajectory points are verified (0 remaining paths).
