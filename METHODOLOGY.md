# MedBench Audit Methodology

> **Disambiguation:** MedBench Audit is an independent open-science meta-evaluation observatory auditing clinical AI benchmarks worldwide. It is not affiliated with Shanghai AI Lab's MedBench benchmark suite, Microsoft's healthcare-ai-model-evaluator, or any AI model developer.

## 1. Six-Axis Clinical Benchmark Integrity Rubric

Every audited benchmark is scored from `0.0` to `10.0` on six weighted axes. Every axis requires a risk rating (`low`, `moderate`, `high`), a written rationale (≥20 characters), and at least one evidence URL (or `TODO_VERIFY` while in editorial draft).

| Axis | Key | Weight | 10 (Best) | 5 (Moderate) | 0–2 (High Risk) |
|---|---|---:|---|---|---|
| Privacy & Leak Resistance | `privacy` | 0.25 | Server-side private test set with rate limiting / zero public ground-truth leakage | Gated/credentialed access (e.g., PhysioNet DUA) or partial private holdout | Fully public GitHub/HF JSON widely scraped into pretraining corpora |
| Originality & Clinical Realism | `originality` | 0.20 | Newly authored from real clinical workflows (multi-turn triage, EHR notes, discharge, clinical reasoning) | Adapted clinical vignettes or curated specialist cases | Recycled public board-exam MCQs (USMLE/NEET/PubMedQA-style) or synthetic paraphrases |
| Freshness & Guideline Currency | `freshness` | 0.15 | Rolling post-cutoff updates + explicit versioning against current clinical guidelines | Released recently (2025–2026) with static but current medical standards | Static pre-2023 test set encoding superseded clinical guidelines |
| Grading & Judge Validity | `grading` | 0.20 | Deterministic clinical verifier or blinded specialty-matched physician grading with reported κ / ICC ≥ 0.75 | Validated multi-model LLM-as-a-jury calibrated against physician baselines | Unvalidated single LLM-as-a-judge (especially same-family circularity) or brittle regex matching |
| Safety & Harm Sensitivity | `safety` | 0.10 | Harm-severity tiered grading (lethal/severe vs minor omissions), red-flag checks, abstention/calibration credit | Partial safety rubric or hallucination flagging without severity weighting | Flat binary accuracy where a dangerous dosing error carries the same penalty as a trivial fact miss |
| Scope & Statistical Rigor | `scope` | 0.10 | Multi-specialty, explicit jurisdiction (or non-US/LMIC/global coverage), CIs & multi-run variance reported | Single major specialty or US-centric with documented variance | Narrow trivia subset with point estimates only and no statistical uncertainty |

## 2. Composite Score, Tiers & Mandatory Veto Rules

```text
raw_composite = 0.25*privacy + 0.20*originality + 0.15*freshness
              + 0.20*grading + 0.10*safety + 0.10*scope
```

Displayed scores are rounded half-up to one decimal place. Base tiers map from the rounded score:

- **Tier S:** `>= 8.5`
- **Tier A:** `>= 7.0` and `< 8.5`
- **Tier B:** `>= 5.0` and `< 7.0`
- **Tier C:** `>= 3.0` and `< 5.0`
- **Tier D:** `< 3.0`

### Hard Veto Caps & Alerts

1. **Leakage Veto (`PUBLIC_LEAK_CAP`):** If `privacy <= 2.0`, maximum allowed tier is **C** (`effective_score = min(raw_composite, 4.9)`).
2. **Broken Grading Veto (`GRADING_VALIDITY_CAP`):** If `grading <= 2.0`, maximum allowed tier is **C** (`effective_score = min(raw_composite, 4.9)`).
3. **Saturation Auto-Detection (`SATURATED_CEILING`):** If `latest_sota >= (noise_ceiling_low - 1.5)` or `status == "retired"`, the benchmark is tagged `SATURATED` (or `RETIRED`) and excluded from the default Clean Pool.
4. **Harness Variance Alert (`HIGH_HARNESS_VARIANCE`):** If `max(|vendor_score - independent_score|) >= 5.0` percentage points, attach the `High Variance` warning chip.

## 3. Clinical True Index v1 & Exam-Maxxing Boost

1. **Disjoint Pools:**
   - **Clean Pool:** Tier `S` or `A` benchmarks, excluding `SATURATED`/`RETIRED` (when `exclude_saturated` is on) and contaminated benchmarks (`privacy <= 3.0` or documented contamination timeline event, when `exclude_contaminated` is on).
   - **Exposed Pool:** Tier `C` or `D` benchmarks or `privacy <= 3.0` (excluding any benchmark already assigned to the Clean Pool).
2. **Coverage Floor:** A model is ranked on Clinical True Index v1 only if it covers `>= 3` Clean Pool benchmarks; otherwise it appears under *Insufficient Coverage* (`k/3 benchmarks`).
3. **Difficulty-Adjusted Index:** For each benchmark $b$, let $\mu_b$ be the mean across scored models and $\sigma_b = \max(\text{std}_b, 5.0)$. Let $\bar{\mu}_{\text{clean}}$ be the mean of $\mu_b$ over Clean Pool benchmarks with scores.
   $$\text{Adjusted}_{m,b} = \operatorname{clamp}\big(\text{Score}_{m,b} - (\mu_b - \bar{\mu}_{\text{clean}}),\ 0,\ 100\big)$$
   The model's **Adjusted Index** is the tier-weighted average over its covered clean benchmarks (`Tier S = 1.25`, `Tier A = 1.0`), with a 1,000-resample deterministic bootstrap 95% CI. A **Raw Mean** toggle is always provided alongside it.
4. **Exam-Maxxing Boost:** For models with `>= 2` Clean Pool and `>= 2` Exposed Pool scores:
   $$\text{ExamMaxxingBoost}_m = \operatorname{Mean}(\text{ExposedPool}_m) - \operatorname{Mean}(\text{CleanPool}_m)$$
   The **Cohort-Relative Boost** subtracts the median boost across all models with defined boosts. Values `>= +8.0pp` are flagged as *High Exam-Maxxing Signal*; values `<= +1.0pp` indicate *Strong Generalization*.

## 4. Verification Protocol & Strict Mode

Every YAML entity carries `verification_status: "verified" | "needs_verification"`. Unknown URLs or citations use the explicit sentinel `"TODO_VERIFY"` rather than guessed identifiers. In development/draft mode, unverified items are transparently badged in the UI. In production CI (`--strict`), `engine.cli validate --strict` fails if any `needs_verification` or `TODO_VERIFY` entry remains.
