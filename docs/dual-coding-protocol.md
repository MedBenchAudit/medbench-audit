# Blinded 10-Benchmark Dual-Coding IRR Protocol

**Status:** Protocol Ready (Current Registry = Single-Rater Audit)  
**Target Collaborators:** 1–2 clinical/ML evaluators blinded to existing `registry/benchmarks/*.yaml` scores  
**IRR Implementation:** `engine/irr.py` (`weighted_cohens_kappa`, `icc_two_way_agreement`)

---

## 1. Stratified Sample (10 Benchmarks)

| Stratum | Current Tier | Benchmark Slug | Metric Family | Primary Evidence Source |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Tier A | `healthbench-professional` | `rubric_score` | https://arxiv.org/abs/2604.27470 |
| 2 | Tier A | `medhelm` | `pairwise_win_rate` | https://crfm.stanford.edu/helm/medhelm/latest/ |
| 3 | Tier B | `fhir-agentbench` | `binomial_proportion` | https://github.com/verily-src/fhir-agentbench |
| 4 | Tier B | `clinhallu` | `composite_or_f1` | https://arxiv.org/abs/2506.03812 |
| 5 | Tier B | `medxpertqa-mm` | `binomial_proportion` | https://arxiv.org/abs/2501.18362 |
| 6 | Tier C | `medcalc-bench` | `binomial_proportion` | https://arxiv.org/abs/2406.12036 |
| 7 | Tier C | `agentclinic` | `binomial_proportion` | https://arxiv.org/abs/2405.07960 |
| 8 | Tier C | `med-halt` | `binomial_proportion` | https://arxiv.org/abs/2307.15343 |
| 9 | Tier D | `medqa-usmle` | `binomial_proportion` | https://arxiv.org/abs/2009.13081 |
| 10 | Tier D | `pubmedqa` | `binomial_proportion` | https://arxiv.org/abs/1909.06146 |

---

## 2. Scoring Anchor Rubric (0.0 – 10.0 per Axis)

- **Privacy & Leak Resistance (25%):** `0–2` public GitHub/HF JSON test set; `5` gated/DUA or partial holdout; `9–10` server-side private holdout with rate limits.
- **Originality & Clinical Realism (20%):** `0–2` recycled board MCQs; `5` adapted clinical vignettes; `9–10` newly authored EHR/clinical workflows.
- **Freshness & Guideline Currency (15%):** `0–2` static pre-2023 guidelines; `5` static 2025–2026 release; `9–10` rolling post-cutoff updates.
- **Grading & Judge Validity (20%):** `0–2` uncalibrated single judge or brittle regex; `5` calibrated multi-model jury; `9–10` deterministic FHIR/coder verifier or blinded physician panel.
- **Safety & Harm Sensitivity (10%):** `0–2` flat binary accuracy; `5` partial safety rubric; `9–10` harm-severity tiered grading with abstention checks.
- **Scope & Statistical Rigor (10%):** `0–2` narrow point estimates; `5` single-specialty with variance; `9–10` multi-specialty with CIs and multi-run variance.
- **Axis 7 — Execution Fidelity (`v3`):** `0–3` static QA; `4–6` rubric simulation; `7–10` live FHIR/EHR/SQL tool execution.
- **Axis 8 — Replication Integrity (`v3`):** `0–3` unverified vendor chart; `4–6` full-protocol self-report; `7–10` independent third-party multi-run replication.

---

## 3. Blinded Worksheet & `engine.irr` Computation

Each blinded collaborator records scores (`0.0–10.0`) per axis in a clean JSON/CSV worksheet without reading the primary rater's YAML scores first, then computes agreement locally:

```python
from engine.irr import icc_two_way_agreement, weighted_cohens_kappa

kappa_q = weighted_cohens_kappa(rater_a, rater_b, weights="quadratic")
icc_2_1 = icc_two_way_agreement([[a, b] for a, b in zip(rater_a, rater_b)])
print(f"Quadratic kappa={kappa_q:.4f}, ICC(2,1)={icc_2_1:.4f}")
```

Target threshold prior to journal/medRxiv submission: quadratic weighted $\kappa \ge 0.75$ and $\text{ICC}(2,1) \ge 0.75$ across all audited axes.
