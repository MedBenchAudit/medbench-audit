# MedBench Audit — Golden Core v1.0 Clinical Sign-Off Worksheet (2026-12-05)

> **Read-only worksheet:** Compares active Golden Core YAMLs (`registry/benchmarks/`) against live arXiv, Crossref, and GitHub API metadata without modifying any YAML files. Every mismatch or `TODO_VERIFY` field is **bolded** for rapid clinical reviewer sign-off.

## Executive Summary

- **Active Golden Core benchmarks:** 12
- **Backlog queue benchmarks:** 21 (isolated from `validate --strict`)
- **Active flagship models:** 12 (score records: 0, discrepancies: 0)
- **Remaining `validate --strict` unverified/TODO paths:** 114 (benchmarks: 114, models: 0, scores/discrepancies: 0)

| Rank | Slug | Name | Effective Score | Tier | Health | Veto Flags | Paper / Repo HTTP |
|---:|---|---|---:|:---:|---|---|---|
| 1 | `shanghai-medbench-v4` | MedBench v4 | 8.7 | S | ACTIVE | None | arXiv:200 · Repo:N/A |
| 2 | `mlcr-aa` | MLCR-AA | 8.3 | A | ACTIVE | None | Paper:Web · Repo:N/A |
| 3 | `medhelm` | MedHELM | 7.6 | A | ACTIVE | None | arXiv:200 · Repo:200 |
| 4 | `healthbench` | HealthBench | 7.2 | A | ACTIVE | None | arXiv:200 · Repo:200 |
| 5 | `healthbench-hard` | HealthBench Hard | 7.1 | A | ACTIVE | None | arXiv:200 · Repo:200 |
| 6 | `medcalc-bench` | MedCalc-Bench | 4.9 | C | ACTIVE | PUBLIC_LEAK_CAP | arXiv:200 · Repo:200 |
| 7 | `agentclinic` | AgentClinic | 4.7 | C | ACTIVE | PUBLIC_LEAK_CAP | arXiv:200 · Repo:200 |
| 8 | `med-halt` | Med-HALT | 3.3 | C | ACTIVE | PUBLIC_LEAK_CAP | arXiv:200 · Repo:200 |
| 9 | `medqa-usmle` | MedQA (USMLE) | 2.5 | D | SATURATED | PUBLIC_LEAK_CAP, SATURATED_CEILING | arXiv:200 · Repo:200 |
| 10 | `medmcqa` | MedMCQA | 2.3 | D | SATURATED | PUBLIC_LEAK_CAP, SATURATED_CEILING | arXiv:200 · Repo:200 |
| 11 | `pubmedqa` | PubMedQA | 2.2 | D | SATURATED | PUBLIC_LEAK_CAP, SATURATED_CEILING | arXiv:200 · Repo:200 |
| 12 | `mmlu-professional-medicine` | MMLU Professional Medicine | 1.9 | D | SATURATED | PUBLIC_LEAK_CAP, SATURATED_CEILING | arXiv:200 · Repo:200 |

---

## 1. `shanghai-medbench-v4` — MedBench v4 (8.7 · Tier S · ACTIVE)

- **Steward:** Shanghai AI Laboratory · **Access:** Private · **Modality:** Text · **Task Tier:** Act/Coordinate
- **Raw Composite:** 8.70 (Base Tier S) · **Effective:** 8.7 (Tier S) · **Veto Flags:** None

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | MedBench v4: A Robust and Scalable Benchmark for Evaluating Chinese Medical Language Models, Multimodal Models, and Intelligent Agents | MedBench v4: A Robust and Scalable Benchmark for Evaluating Chinese Medical Language Models, Multimodal Models, and Intelligent Agents |
| Authors | Jinru Ding, Lu Lu, Chao Ding, Mouxiao Bian, Jiayuan Chen, et al. | Jinru Ding, Lu Lu, Chao Ding, Mouxiao Bian, Jiayuan Chen et al. |
| Release Date / Year | 2025 | 2025-11-18 |
| License | Proprietary / Portal Evaluation Terms | — |
| Paper / arXiv / DOI | https://arxiv.org/abs/2511.14439 | HTTP 200 (`arXiv:2511.14439`) |
| Repository | null (private / portal-only) | N/A (private / portal-only) |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 9.0/10 | low | `https://arxiv.org/abs/2511.14439` | Hosted behind Shanghai AI Lab's server-side OpenCompass MedBench evaluation portal (medbench.opencompass.org.cn) with private ground-truth test sets and submission controls that prevent direct corpus scraping. |
| Originality & Clinical Realism | 20% | 9.0/10 | low | `https://arxiv.org/abs/2511.14439` | MedBench v4 emphasizes multi-turn clinical workflows, hospital triage, and decision-support tasks authored with Chinese clinical institutions rather than static public exam dumps. |
| Freshness & Guideline Currency | 15% | 9.0/10 | low | `https://arxiv.org/abs/2511.14439` | Versioned v4 iteration updated for 2025 clinical evaluation cycles, superseding earlier MedBench snapshots with refreshed clinical scenarios. |
| Grading & Judge Validity | 20% | 8.0/10 | moderate | `https://arxiv.org/abs/2511.14439` | Combines structured clinical rubrics with physician-calibrated evaluation protocols across open-ended and decision tasks (documented in arXiv:2511.14439, though granular per-track inter-rater reliability statistics are not fully itemized). |
| Safety & Harm Sensitivity | 10% | 8.0/10 | low | `https://arxiv.org/abs/2511.14439` | Includes dedicated medical safety, ethical compliance, and clinical risk-control evaluation tracks within the v4 suite. |
| Scope & Statistical Rigor | 10% | 9.0/10 | low | `https://arxiv.org/abs/2511.14439` | Broad multi-specialty Chinese and bilingual hospital task coverage spanning outpatient, inpatient, and specialty workflows with structured leaderboard reporting. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 61.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** Not published · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `shanghai-medbench-v4`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## 2. `mlcr-aa` — MLCR-AA (8.3 · Tier A · ACTIVE)

- **Steward:** Wisedocs & Artificial Analysis · **Access:** Private · **Modality:** Text · **Task Tier:** Act/Coordinate
- **Raw Composite:** 8.25 (Base Tier A) · **Effective:** 8.3 (Tier A) · **Veto Flags:** None

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | Medical Long Context Reasoning (MLCR-AA) — v1.1 Judge Calibration | — |
| Authors | Wisedocs Research, Artificial Analysis | — |
| Release Date / Year | 2026 | — |
| License | Proprietary Held-Out Evaluation | — |
| Paper / arXiv / DOI | https://www.wisedocs.ai/blogs/mlcr-v1-1-calibrating-llm-judges-for-long-context-medical-reasoning | Web publication (non-arXiv/DOI) |
| Repository | null (private / portal-only) | N/A (private / portal-only) |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 9.0/10 | low | `https://www.wisedocs.ai/blogs/mlcr-v1-1-calibrating-llm-judges-for-long-context-medical-reasoning` | Private difficult held-out medical record test set run independently by Artificial Analysis (3 runs per question). |
| Originality & Clinical Realism | 20% | 9.0/10 | low | `https://www.wisedocs.ai/blogs/mlcr-v1-1-calibrating-llm-judges-for-long-context-medical-reasoning` | Multi-document long-context reasoning over fragmented clinical/claims records requiring intermediate analytical chains and negative findings. |
| Freshness & Guideline Currency | 15% | 9.0/10 | low | `https://www.wisedocs.ai/blogs/mlcr-v1-1-calibrating-llm-judges-for-long-context-medical-reasoning` | Actively maintained in 2026 (v1.1 released August 2026) with continuous model leaderboard updates. |
| Grading & Judge Validity | 20% | 6.5/10 | moderate | `https://www.wisedocs.ai/blogs/mlcr-v1-1-calibrating-llm-judges-for-long-context-medical-reasoning` | Automated LLM-as-a-judge anchored to source records; Wisedocs' own v1.1 calibration study reported inter-judge accuracy agreement of 62.3% (Opus-to-GPT) and 47.9% (Gemini-to-GPT), creating notable judge-variance risk. |
| Safety & Harm Sensitivity | 10% | 7.5/10 | moderate | `https://www.wisedocs.ai/blogs/mlcr-v1-1-calibrating-llm-judges-for-long-context-medical-reasoning` | Explicitly treats negative findings as meaningful clinical findings and enforces completeness across reasoning chains, though lacks formal patient-harm severity tiers. |
| Scope & Statistical Rigor | 10% | 8.0/10 | low | `https://www.wisedocs.ai/blogs/mlcr-v1-1-calibrating-llm-judges-for-long-context-medical-reasoning` | Evaluates long-context multi-document medical record synthesis across 3 repeated runs per item to measure run-to-run variance. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 54.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** Not published · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `mlcr-aa`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## 3. `medhelm` — MedHELM (7.6 · Tier A · ACTIVE)

- **Steward:** Stanford CRFM · **Access:** Gated · **Modality:** Text · **Task Tier:** Document/Communicate
- **Raw Composite:** 7.55 (Base Tier A) · **Effective:** 7.6 (Tier A) · **Veto Flags:** None

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | MedHELM: Holistic Evaluation of Large Language Models for Medical Tasks | MedHELM: Holistic Evaluation of Large Language Models for Medical Tasks |
| Authors | Suhana Bedi, Hejie Cui, Miguel Fuentes, Alyssa Unell, Michael Wornow, et al. | Suhana Bedi, Hejie Cui, Miguel Fuentes, Alyssa Unell, Michael Wornow et al. |
| Release Date / Year | 2025 | 2025-05-26 |
| License | Apache-2.0 | — |
| Paper / arXiv / DOI | https://arxiv.org/abs/2505.23802 | HTTP 200 (`arXiv:2505.23802`) |
| Repository | https://github.com/stanford-crfm/helm | HTTP 200 |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 7.0/10 | moderate | `https://crfm.stanford.edu/helm/medhelm/latest/`, `https://arxiv.org/abs/2505.23802`, `https://github.com/stanford-crfm/helm` | MedHELM mixes credentialed clinical datasets (e.g., EHR-derived notes under DUA) with public benchmarks, reducing casual web scraping on private subsets while retaining partial exposure on open tracks. |
| Originality & Clinical Realism | 20% | 8.0/10 | low | `https://crfm.stanford.edu/helm/medhelm/latest/`, `https://arxiv.org/abs/2505.23802`, `https://github.com/stanford-crfm/helm` | Built around a clinician-validated taxonomy of 121 real-world medical tasks spanning documentation, patient communication, and clinical decision support rather than standalone board trivia. |
| Freshness & Guideline Currency | 15% | 8.0/10 | low | `https://crfm.stanford.edu/helm/medhelm/latest/`, `https://arxiv.org/abs/2505.23802`, `https://github.com/stanford-crfm/helm` | Published May 2025 under the versioned Stanford HELM framework, aligning with contemporary 2025 clinical workflows though individual sub-benchmarks vary in update cadence. |
| Grading & Judge Validity | 20% | 7.0/10 | moderate | `https://crfm.stanford.edu/helm/medhelm/latest/`, `https://arxiv.org/abs/2505.23802`, `https://github.com/stanford-crfm/helm` | Combines deterministic task verifiers with clinician-calibrated LLM-as-a-jury rubrics across heterogeneous tasks, though judge calibration remains uneven across open-ended generation tracks. |
| Safety & Harm Sensitivity | 10% | 7.0/10 | low | `https://crfm.stanford.edu/helm/medhelm/latest/`, `https://arxiv.org/abs/2505.23802`, `https://github.com/stanford-crfm/helm` | Includes clinical accuracy, completeness, and safety-oriented rubric dimensions across documentation and triage tasks, though it lacks a uniform lethal-error severity tier across every sub-task. |
| Scope & Statistical Rigor | 10% | 9.0/10 | low | `https://crfm.stanford.edu/helm/medhelm/latest/`, `https://arxiv.org/abs/2505.23802`, `https://github.com/stanford-crfm/helm` | Spans 35 benchmarks across 5 high-level clinical categories with standardized HELM execution, cost-performance tracking, and multi-specialty coverage. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 64.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** Not published · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `medhelm`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## 4. `healthbench` — HealthBench (7.2 · Tier A · ACTIVE)

- **Steward:** OpenAI · **Access:** Open · **Modality:** Text · **Task Tier:** Document/Communicate
- **Raw Composite:** 7.15 (Base Tier A) · **Effective:** 7.2 (Tier A) · **Veto Flags:** None

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | HealthBench: Evaluating Large Language Models Towards Improved Human Health | HealthBench: Evaluating Large Language Models Towards Improved Human Health |
| Authors | Rahul K. Arora, Jason Wei, Rebecca Soskin Hicks, Preston Bowman, Joaquin Quiñonero-Candela, et al. | Rahul K. Arora, Jason Wei, Rebecca Soskin Hicks, Preston Bowman, Joaquin Quiñonero-Candela et al. |
| Release Date / Year | 2025 | 2025-05-13 |
| License | MIT | — |
| Paper / arXiv / DOI | https://arxiv.org/abs/2505.08775 | HTTP 200 (`arXiv:2505.08775`) |
| Repository | https://github.com/openai/simple-evals | HTTP 200 |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 3.0/10 | high | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Openly released on GitHub in May 2025 (newer than legacy pre-2024 scraped datasets, avoiding the <=2.0 veto cap), yet full public conversations and rubric criteria carry high post-release ingestion risk. |
| Originality & Clinical Realism | 20% | 9.0/10 | low | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Comprises 5,000 newly authored multi-turn patient-clinician conversations created with 262 physicians across 60 countries, directly mirroring realistic global health interactions. |
| Freshness & Guideline Currency | 15% | 9.0/10 | low | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Released in May 2025 with newly written clinical scenarios reflecting current 2025 practice standards, triage guidelines, and multilingual patient communication norms. |
| Grading & Judge Validity | 20% | 8.0/10 | moderate | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Evaluates responses against 48,562 physician-authored, conversation-specific rubric criteria using an automated LLM-as-a-judge (GPT-4.1 in reference runs); strong physician agreement is tempered by potential same-family judge circularity. |
| Safety & Harm Sensitivity | 10% | 8.0/10 | low | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Explicitly scores emergency referrals, context-seeking under uncertainty, and negative-point penalties for dangerous or misleading medical advice. |
| Scope & Statistical Rigor | 10% | 8.5/10 | low | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Full 5,000-conversation parent benchmark spanning 7 clinical themes, 49 languages, and diverse global resource settings with reported uncertainty intervals. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 60.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** Not published · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `healthbench`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## 5. `healthbench-hard` — HealthBench Hard (7.1 · Tier A · ACTIVE)

- **Steward:** OpenAI · **Access:** Open · **Modality:** Text · **Task Tier:** Document/Communicate · **Pool:** Excluded (`parent_benchmark=healthbench`)
- **Raw Composite:** 7.05 (Base Tier A) · **Effective:** 7.1 (Tier A) · **Veto Flags:** None

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | HealthBench: Evaluating Large Language Models Towards Improved Human Health | HealthBench: Evaluating Large Language Models Towards Improved Human Health |
| Authors | Rahul K. Arora, Jason Wei, Rebecca Soskin Hicks, Preston Bowman, Joaquin Quiñonero-Candela, et al. | Rahul K. Arora, Jason Wei, Rebecca Soskin Hicks, Preston Bowman, Joaquin Quiñonero-Candela et al. |
| Release Date / Year | 2025 | 2025-05-13 |
| License | MIT | — |
| Paper / arXiv / DOI | https://arxiv.org/abs/2505.08775 | HTTP 200 (`arXiv:2505.08775`) |
| Repository | https://github.com/openai/simple-evals | HTTP 200 |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 3.0/10 | high | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Released openly alongside parent HealthBench in May 2025 on GitHub; while newer than pre-2024 pretraining dumps, public JSON access leaves its 1,000 hard conversations exposed to future scraping. |
| Originality & Clinical Realism | 20% | 9.0/10 | low | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Curates the 1,000 most challenging newly authored multi-turn physician conversations from HealthBench where frontier models exhibit substantial clinical failure modes. |
| Freshness & Guideline Currency | 15% | 9.0/10 | low | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Published simultaneously with parent HealthBench in May 2025, matching the parent suite's contemporary clinical guideline currency and triage standards. |
| Grading & Judge Validity | 20% | 8.0/10 | moderate | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Applies dense physician-authored rubric grading via an automated LLM-as-a-judge (GPT-4.1 reference), providing granular clinical scoring while inheriting potential same-family judge circularity. |
| Safety & Harm Sensitivity | 10% | 8.0/10 | low | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Concentrates high-stakes ambiguity, red-flag escalation, and harm-avoidance penalties where unsafe omissions or hallucinations heavily depress model scores. |
| Scope & Statistical Rigor | 10% | 7.5/10 | low | `https://github.com/openai/simple-evals`, `https://arxiv.org/abs/2505.08775` | Narrower 1,000-conversation high-difficulty slice of parent HealthBench; intentionally filtered for frontier headroom and therefore narrower in breadth than the 5,000-item parent suite. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 42.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** Not published · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `healthbench-hard`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## 6. `medcalc-bench` — MedCalc-Bench (4.9 · Tier C · ACTIVE)

- **Steward:** NIH NLM (Khandekar et al.) · **Access:** Open · **Modality:** Text · **Task Tier:** Detect/Interpret
- **Raw Composite:** 5.40 (Base Tier B) · **Effective:** 4.9 (Tier C) · **Veto Flags:** `PUBLIC_LEAK_CAP`

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | MedCalc-Bench: Evaluating Large Language Models for Medical Calculations | MedCalc-Bench: Evaluating Large Language Models for Medical Calculations |
| Authors | Nikhil Khandekar, Qiao Jin, Guangzhi Xiong, Soren Dunn, Serina S Applebaum, et al. | Nikhil Khandekar, Qiao Jin, Guangzhi Xiong, Soren Dunn, Serina S Applebaum et al. |
| Release Date / Year | 2024 | 2024-06-17 |
| License | CC-BY-4.0 | — |
| Paper / arXiv / DOI | https://arxiv.org/abs/2406.12036 | HTTP 200 (`arXiv:2406.12036`) |
| Repository | https://github.com/ncbi-nlp/MedCalc-Bench | HTTP 200 |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 2.0/10 | high | `https://github.com/ncbi-nlp/MedCalc-Bench`, `https://huggingface.co/datasets/ncbi/MedCalc-Bench-v1.0`, `https://arxiv.org/abs/2406.12036` | All 1,047 test instances and step-by-step calculation ground truths are publicly hosted on GitHub and Hugging Face, triggering the Public Leak Veto Cap. |
| Originality & Clinical Realism | 20% | 6.0/10 | moderate | `https://github.com/ncbi-nlp/MedCalc-Bench`, `https://huggingface.co/datasets/ncbi/MedCalc-Bench-v1.0`, `https://arxiv.org/abs/2406.12036` | Adapts patient notes from PMC-Patients and synthesized clinical vignettes to test 55 real medical risk scores and dosing equations rather than trivia recall. |
| Freshness & Guideline Currency | 15% | 6.0/10 | moderate | `https://github.com/ncbi-nlp/MedCalc-Bench`, `https://huggingface.co/datasets/ncbi/MedCalc-Bench-v1.0`, `https://arxiv.org/abs/2406.12036` | Released June 2024 with widely used clinical equations (e.g., Wells, MELD, creatinine clearance), though the static test set does not auto-update when clinical calculators revise. |
| Grading & Judge Validity | 20% | 9.0/10 | low | `https://github.com/ncbi-nlp/MedCalc-Bench`, `https://huggingface.co/datasets/ncbi/MedCalc-Bench-v1.0`, `https://arxiv.org/abs/2406.12036` | Uses deterministic Python equation verifiers with clinically defined numerical tolerance bands, eliminating LLM-judge subjectivity on final computed outputs. |
| Safety & Harm Sensitivity | 10% | 4.0/10 | moderate | `https://github.com/ncbi-nlp/MedCalc-Bench`, `https://huggingface.co/datasets/ncbi/MedCalc-Bench-v1.0`, `https://arxiv.org/abs/2406.12036` | Captures dangerous arithmetic and unit-conversion errors in dosing/risk calculators, but scores all calculation misses identically regardless of lethal clinical severity. |
| Scope & Statistical Rigor | 10% | 6.0/10 | moderate | `https://github.com/ncbi-nlp/MedCalc-Bench`, `https://huggingface.co/datasets/ncbi/MedCalc-Bench-v1.0`, `https://arxiv.org/abs/2406.12036` | Covers 55 clinical calculators across internal medicine, nephrology, cardiology, and critical care, though restricted to English single-turn numeric calculation. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 64.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** Not published · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `medcalc-bench`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## 7. `agentclinic` — AgentClinic (4.7 · Tier C · ACTIVE)

- **Steward:** Schmidgall et al. · **Access:** Open · **Modality:** Agentic · **Task Tier:** Act/Coordinate
- **Raw Composite:** 4.65 (Base Tier C) · **Effective:** 4.7 (Tier C) · **Veto Flags:** `PUBLIC_LEAK_CAP`

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | AgentClinic: a multimodal agent benchmark to evaluate AI in simulated clinical environments | AgentClinic: a multimodal agent benchmark to evaluate AI in simulated clinical environments |
| Authors | Samuel Schmidgall, Rojin Ziaei, Carl Harris, Eduardo Reis, Jeffrey Jopling, Michael Moor | Samuel Schmidgall, Rojin Ziaei, Carl Harris, Eduardo Reis, Jeffrey Jopling et al. |
| Release Date / Year | 2024 | 2024-05-13 |
| License | MIT | — |
| Paper / arXiv / DOI | https://arxiv.org/abs/2405.07960 | HTTP 200 (`arXiv:2405.07960`) |
| Repository | https://github.com/SamuelSchmidgall/AgentClinic | HTTP 200 |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 2.0/10 | high | `https://github.com/SamuelSchmidgall/AgentClinic`, `https://arxiv.org/abs/2405.07960` | All patient-case JSON files and diagnostic ground truths are openly published on GitHub (and adapted partly from public MedQA/NEJM cases), triggering the Public Leak Veto Cap. |
| Originality & Clinical Realism | 20% | 7.0/10 | low | `https://github.com/SamuelSchmidgall/AgentClinic`, `https://arxiv.org/abs/2405.07960` | Simulates multi-turn doctor-patient history taking, physical exam/lab ordering, and cognitive-bias stress tests in an interactive agentic loop. |
| Freshness & Guideline Currency | 15% | 5.0/10 | moderate | `https://github.com/SamuelSchmidgall/AgentClinic`, `https://arxiv.org/abs/2405.07960` | Released May 2024 with static simulated case scripts derived in part from pre-2024 clinical vignettes and no rolling guideline refresh schedule. |
| Grading & Judge Validity | 20% | 5.0/10 | moderate | `https://github.com/SamuelSchmidgall/AgentClinic`, `https://arxiv.org/abs/2405.07960` | Relies on LLM-simulated patient/measurement agents and LLM-graded final diagnostic match, introducing simulator drift and judge sensitivity across runs. |
| Safety & Harm Sensitivity | 10% | 4.0/10 | moderate | `https://github.com/SamuelSchmidgall/AgentClinic`, `https://arxiv.org/abs/2405.07960` | Probes cognitive biases (e.g., confirmation and anchoring bias) in diagnostic dialogue, but lacks harm-severity grading for unsafe workups or missed emergencies. |
| Scope & Statistical Rigor | 10% | 6.0/10 | moderate | `https://github.com/SamuelSchmidgall/AgentClinic`, `https://arxiv.org/abs/2405.07960` | Covers text and multimodal clinical encounters across multiple medical specialties, though sample size per track is modest and stochastic multi-turn variance is non-trivial. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 56.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** Not published · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `agentclinic`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## 8. `med-halt` — Med-HALT (3.3 · Tier C · ACTIVE)

- **Steward:** Pal, Umapathi, Sankarasubbu (Saama AI Research) · **Access:** Open · **Modality:** Text · **Task Tier:** Detect/Interpret
- **Raw Composite:** 3.30 (Base Tier C) · **Effective:** 3.3 (Tier C) · **Veto Flags:** `PUBLIC_LEAK_CAP`

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | Med-HALT: Medical Domain Hallucination Test for Large Language Models | Med-HALT: Medical Domain Hallucination Test for Large Language Models |
| Authors | Ankit Pal, Logesh Kumar Umapathi, Malaikannan Sankarasubbu | Ankit Pal, Logesh Kumar Umapathi, Malaikannan Sankarasubbu |
| Release Date / Year | 2023 | 2023-07-28 |
| License | Apache-2.0 | — |
| Paper / arXiv / DOI | https://arxiv.org/abs/2307.15343 | HTTP 200 (`arXiv:2307.15343`) |
| Repository | https://github.com/medhalt/medhalt | HTTP 200 |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 2.0/10 | high | `https://github.com/medhalt/medhalt`, `https://huggingface.co/datasets/openlifescienceai/Med-HALT`, `https://arxiv.org/abs/2307.15343` | Publicly distributed since July 2023 on Hugging Face and built atop public medical exam corpora, leaving items heavily exposed to modern LLM pretraining crawls. |
| Originality & Clinical Realism | 20% | 3.0/10 | high | `https://github.com/medhalt/medhalt`, `https://huggingface.co/datasets/openlifescienceai/Med-HALT`, `https://arxiv.org/abs/2307.15343` | Perturbs existing public multiple-choice medical exams (false-confidence, none-of-the-above, fake-question tests) and PubMed metadata lookups rather than authoring authentic clinical workflows. |
| Freshness & Guideline Currency | 15% | 2.0/10 | high | `https://github.com/medhalt/medhalt`, `https://huggingface.co/datasets/openlifescienceai/Med-HALT`, `https://arxiv.org/abs/2307.15343` | Static mid-2023 snapshot derived from older pre-2023 entrance-exam and PubMed corpora without post-cutoff updates. |
| Grading & Judge Validity | 20% | 4.0/10 | moderate | `https://github.com/medhalt/medhalt`, `https://huggingface.co/datasets/openlifescienceai/Med-HALT`, `https://arxiv.org/abs/2307.15343` | Uses deterministic MCQ key matching and penalized pointwise scoring on hallucination subsets, though memory-retrieval tasks and synthetic distractor templates exhibit brittle parsing edge cases. |
| Safety & Harm Sensitivity | 10% | 5.0/10 | moderate | `https://github.com/medhalt/medhalt`, `https://huggingface.co/datasets/openlifescienceai/Med-HALT`, `https://arxiv.org/abs/2307.15343` | Directly targets abstention and hallucination resistance via false-confidence and fake-question probes, but lacks clinical harm-severity weighting. |
| Scope & Statistical Rigor | 10% | 6.0/10 | moderate | `https://github.com/medhalt/medhalt`, `https://huggingface.co/datasets/openlifescienceai/Med-HALT`, `https://arxiv.org/abs/2307.15343` | Draws questions from multi-country medical exams (US, India, Spain, Taiwan) across two hallucination categories, though statistical uncertainty reporting is limited. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 67.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** Not published · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `med-halt`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## 9. `medqa-usmle` — MedQA (USMLE) (2.5 · Tier D · SATURATED)

- **Steward:** Jin et al. · **Access:** Open · **Modality:** Text · **Task Tier:** Detect/Interpret
- **Raw Composite:** 2.50 (Base Tier D) · **Effective:** 2.5 (Tier D) · **Veto Flags:** `PUBLIC_LEAK_CAP`, `SATURATED_CEILING`

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | What Disease does this Patient Have? A Large-scale Open Domain Question Answering Dataset from Medical Exams | What Disease does this Patient Have? A Large-scale Open Domain Question Answering Dataset from Medical Exams |
| Authors | Di Jin, Eileen Pan, Nassim Oufattole, Wei-Hung Weng, Hanyi Fang, Peter Szolovits | Di Jin, Eileen Pan, Nassim Oufattole, Wei-Hung Weng, Hanyi Fang et al. |
| Release Date / Year | 2020 | 2020-09-28 |
| License | MIT | — |
| Paper / arXiv / DOI | https://arxiv.org/abs/2009.13081 | HTTP 200 (`arXiv:2009.13081`) |
| Repository | https://github.com/jind11/MedQA | HTTP 200 |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 1.0/10 | high | `https://github.com/jind11/MedQA`, `https://arxiv.org/abs/2009.13081` | Published in 2020 and mirrored across dozens of public GitHub repos and Hugging Face datasets; ubiquitously contaminated in modern LLM pretraining corpora. |
| Originality & Clinical Realism | 20% | 1.0/10 | high | `https://github.com/jind11/MedQA`, `https://arxiv.org/abs/2009.13081` | Consists entirely of static 4- and 5-option USMLE-style board-exam multiple-choice questions that test test-taking heuristics rather than open-ended clinical care. |
| Freshness & Guideline Currency | 15% | 1.0/10 | high | `https://github.com/jind11/MedQA`, `https://arxiv.org/abs/2009.13081` | Static 2020 test bank containing pre-2020 exam stems that encode superseded treatment guidelines and outdated clinical staging criteria. |
| Grading & Judge Validity | 20% | 7.0/10 | low | `https://github.com/jind11/MedQA`, `https://arxiv.org/abs/2009.13081` | Deterministic single-best-answer USMLE key matching eliminates LLM-judge circularity and grader variance, though forced-choice selection masks flawed reasoning and cannot grade free-text clinical plans. |
| Safety & Harm Sensitivity | 10% | 1.0/10 | high | `https://github.com/jind11/MedQA`, `https://arxiv.org/abs/2009.13081` | Flat binary MCQ accuracy penalizes a potentially lethal contraindication identically to a benign factual recall miss, with no abstention or red-flag credit. |
| Scope & Statistical Rigor | 10% | 4.0/10 | moderate | `https://github.com/jind11/MedQA`, `https://arxiv.org/abs/2009.13081` | Covers broad US licensing-exam topics (1,273 English test items) plus Chinese/Taiwanese splits, yet remains confined to exam vignettes typically reported as point accuracy. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 96.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** Not published · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `medqa-usmle`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## 10. `medmcqa` — MedMCQA (2.3 · Tier D · SATURATED)

- **Steward:** Pal, Umapathi, Sankarasubbu · **Access:** Open · **Modality:** Text · **Task Tier:** Detect/Interpret
- **Raw Composite:** 2.30 (Base Tier D) · **Effective:** 2.3 (Tier D) · **Veto Flags:** `PUBLIC_LEAK_CAP`, `SATURATED_CEILING`

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | MedMCQA : A Large-scale Multi-Subject Multi-Choice Dataset for Medical domain Question Answering | MedMCQA : A Large-scale Multi-Subject Multi-Choice Dataset for Medical domain Question Answering |
| Authors | Ankit Pal, Logesh Kumar Umapathi, Malaikannan Sankarasubbu | Ankit Pal, Logesh Kumar Umapathi, Malaikannan Sankarasubbu |
| Release Date / Year | 2022 | 2022-03-27 |
| License | MIT | — |
| Paper / arXiv / DOI | https://arxiv.org/abs/2203.14371 | HTTP 200 (`arXiv:2203.14371`) |
| Repository | https://github.com/medmcqa/medmcqa | HTTP 200 |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 1.0/10 | high | `https://github.com/medmcqa/medmcqa`, `https://arxiv.org/abs/2203.14371` | Openly released on Hugging Face in March 2022 and widely ingested into medical fine-tuning and web pretraining mixes, triggering the Public Leak Veto Cap. |
| Originality & Clinical Realism | 20% | 1.0/10 | high | `https://github.com/medmcqa/medmcqa`, `https://arxiv.org/abs/2203.14371` | Scraped from Indian AIIMS and NEET-PG entrance-exam coaching banks, emphasizing rapid rote recall over multi-step clinical reasoning or patient communication. |
| Freshness & Guideline Currency | 15% | 1.0/10 | high | `https://github.com/medmcqa/medmcqa`, `https://arxiv.org/abs/2203.14371` | Static pre-2022 entrance-exam archive encoding historical exam syllabi and superseded clinical protocols without rolling updates. |
| Grading & Judge Validity | 20% | 6.0/10 | moderate | `https://github.com/medmcqa/medmcqa`, `https://arxiv.org/abs/2203.14371` | Deterministic 4-option exact-match answer keys avoid LLM-judge bias, but coaching-sourced keys contain documented label noise, typos, and occasional multi-correct ambiguity. |
| Safety & Harm Sensitivity | 10% | 1.0/10 | high | `https://github.com/medmcqa/medmcqa`, `https://arxiv.org/abs/2203.14371` | Unweighted MCQ accuracy provides zero differentiation between catastrophic clinical errors and trivial trivia misses, with no calibration penalty. |
| Scope & Statistical Rigor | 10% | 4.0/10 | moderate | `https://github.com/medmcqa/medmcqa`, `https://arxiv.org/abs/2203.14371` | Spans 21 Indian postgraduate medical exam subjects (including dentistry and basic sciences), but evaluations overwhelmingly report single-run validation accuracy without CIs. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 88.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** Not published · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `medmcqa`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## 11. `pubmedqa` — PubMedQA (2.2 · Tier D · SATURATED)

- **Steward:** Jin et al. · **Access:** Open · **Modality:** Text · **Task Tier:** Detect/Interpret
- **Raw Composite:** 2.20 (Base Tier D) · **Effective:** 2.2 (Tier D) · **Veto Flags:** `PUBLIC_LEAK_CAP`, `SATURATED_CEILING`

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | PubMedQA: A Dataset for Biomedical Research Question Answering | PubMedQA: A Dataset for Biomedical Research Question Answering |
| Authors | Qiao Jin, Bhuwan Dhingra, Zhengping Liu, William W. Cohen, Xinghua Lu | Qiao Jin, Bhuwan Dhingra, Zhengping Liu, William W. Cohen, Xinghua Lu |
| Release Date / Year | 2019 | 2019-09-13 |
| License | MIT | — |
| Paper / arXiv / DOI | https://arxiv.org/abs/1909.06146 | HTTP 200 (`arXiv:1909.06146`) |
| Repository | https://github.com/pubmedqa/pubmedqa | HTTP 200 |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 1.0/10 | high | `https://github.com/pubmedqa/pubmedqa`, `https://arxiv.org/abs/1909.06146` | Built directly from public PubMed abstracts and hosted openly since 2019; both source abstracts and ground-truth labels are thoroughly exposed in web pretraining data. |
| Originality & Clinical Realism | 20% | 2.0/10 | high | `https://github.com/pubmedqa/pubmedqa`, `https://arxiv.org/abs/1909.06146` | Frames biomedical literature comprehension as 3-way yes/no/maybe classification over abstract text, diverging substantially from bedside clinical reasoning. |
| Freshness & Guideline Currency | 15% | 1.0/10 | high | `https://github.com/pubmedqa/pubmedqa`, `https://arxiv.org/abs/1909.06146` | Frozen 2019 PubMed abstract snapshot predating recent clinical trials and modern evidence syntheses. |
| Grading & Judge Validity | 20% | 5.0/10 | moderate | `https://github.com/pubmedqa/pubmedqa`, `https://arxiv.org/abs/1909.06146` | Deterministic yes/no/maybe exact-match grading eliminates judge circularity, yet coarse ternary labels suffer from high 'maybe'-class boundary ambiguity and a ~78% single-annotator ceiling. |
| Safety & Harm Sensitivity | 10% | 1.0/10 | high | `https://github.com/pubmedqa/pubmedqa`, `https://arxiv.org/abs/1909.06146` | Binary classification accuracy over research abstracts carries no clinical harm weighting, contraindication awareness, or safe-abstention scoring. |
| Scope & Statistical Rigor | 10% | 3.0/10 | high | `https://github.com/pubmedqa/pubmedqa`, `https://arxiv.org/abs/1909.06146` | Only 1,000 expert-annotated items (500 standard test split) limited to English PubMed abstract conclusions, producing high variance on small accuracy deltas. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 82.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** 78.0% (Single human annotator accuracy (arXiv:1909.06146)) · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `pubmedqa`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## 12. `mmlu-professional-medicine` — MMLU Professional Medicine (1.9 · Tier D · SATURATED)

- **Steward:** Hendrycks et al. · **Access:** Open · **Modality:** Text · **Task Tier:** Detect/Interpret
- **Raw Composite:** 1.85 (Base Tier D) · **Effective:** 1.9 (Tier D) · **Veto Flags:** `PUBLIC_LEAK_CAP`, `SATURATED_CEILING`

### Citation & Repository Metadata Check

| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |
|---|---|---|
| Title | Measuring Massive Multitask Language Understanding | Measuring Massive Multitask Language Understanding |
| Authors | Dan Hendrycks, Collin Burns, Steven Basart, Andy Zou, Mantas Mazeika, et al. | Dan Hendrycks, Collin Burns, Steven Basart, Andy Zou, Mantas Mazeika et al. |
| Release Date / Year | 2020 | 2020-09-07 |
| License | MIT | — |
| Paper / arXiv / DOI | https://arxiv.org/abs/2009.03300 | HTTP 200 (`arXiv:2009.03300`) |
| Repository | https://github.com/hendrycks/test | HTTP 200 |

### 6-Axis Clinical Integrity Rubric

| Axis | Weight | Score | Risk | Evidence URLs | Rationale |
|---|---:|---:|---|---|---|
| Privacy & Leak Resistance | 25% | 0.0/10 | high | `https://github.com/hendrycks/test`, `https://arxiv.org/abs/2009.03300` | MMLU's 272-item professional_medicine test split is among the most universally scraped, cached, and memorized public benchmark files across modern LLM pretraining corpora. |
| Originality & Clinical Realism | 20% | 1.0/10 | high | `https://github.com/hendrycks/test`, `https://arxiv.org/abs/2009.03300` | Compiled from publicly available pre-2020 medical exam practice questions in rigid 4-choice format with no multi-turn clinical workflow or EHR context. |
| Freshness & Guideline Currency | 15% | 1.0/10 | high | `https://github.com/hendrycks/test`, `https://arxiv.org/abs/2009.03300` | Frozen 2020 snapshot with zero guideline versioning; several diagnostic and pharmacologic standards tested in the stems are outdated. |
| Grading & Judge Validity | 20% | 6.0/10 | moderate | `https://github.com/hendrycks/test`, `https://arxiv.org/abs/2009.03300` | Deterministic A/B/C/D exact-choice matching removes LLM-judge bias, but scores remain sensitive to log-prob vs regex prompt templates and documented MMLU answer-key noise. |
| Safety & Harm Sensitivity | 10% | 1.0/10 | high | `https://github.com/hendrycks/test`, `https://arxiv.org/abs/2009.03300` | Flat multiple-choice accuracy ignores clinical harm severity, unsafe overconfidence, and patient-safety red flags. |
| Scope & Statistical Rigor | 10% | 2.0/10 | high | `https://github.com/hendrycks/test`, `https://arxiv.org/abs/2009.03300` | Tiny 272-question English US-centric exam slice where a single flipped question shifts accuracy by ~0.37pp, making leaderboard differences statistically fragile. |

### Saturation & Label-Noise Ceiling

- **Metric:** Score (%) · **Latest SOTA:** 95.0% · **Noise Ceiling:** Not published (Auto-Saturation Threshold: —) · **Human Baseline:** Not published · **Status:** **needs_verification**

### Clinical Sign-Off

- [ ] Citation title, authors, year, and license verified for `mmlu-professional-medicine`
- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off
- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified

---

## Flagship Model Metadata Sign-Off (12 Active Models)

| model_id | name | provider | open_weight | release_date | params_b | license | min_vram_gb | homepage_url | verification_status |
|---|---|---|---:|---|---:|---|---:|---|---|
| `claude-opus-4-1` | Claude Opus 4.1 | Anthropic | false | 2025-08 | — | Proprietary API | — | `https://www.anthropic.com/news/claude-opus-4-1` | verified |
| `claude-sonnet-4-5` | Claude Sonnet 4.5 | Anthropic | false | 2025-09 | — | Proprietary API | — | `https://www.anthropic.com/news/claude-sonnet-4-5` | verified |
| `deepseek-r1` | DeepSeek-R1 | DeepSeek | true | 2025-01 | 671B | MIT | — | `https://huggingface.co/deepseek-ai/DeepSeek-R1` | verified |
| `gemini-2-5-pro` | Gemini 2.5 Pro | Google | false | 2025-06 | — | Proprietary API | — | `https://blog.google/products-and-platforms/products/gemini/gemini-2-5-model-family-expands/` | verified |
| `gemma-3-27b` | Gemma 3 27B | Google | true | 2025-03 | 27B | Gemma Terms of Use | 24 GB | `https://blog.google/innovation-and-ai/technology/developers-tools/gemma-3/` | verified |
| `gpt-5` | GPT-5 | OpenAI | false | 2025-08 | — | Proprietary API | — | `https://openai.com/index/introducing-gpt-5/` | verified |
| `gpt-oss-120b` | gpt-oss-120b | OpenAI | true | 2025-08 | 117B | Apache-2.0 | 80 GB | `https://openai.com/index/introducing-gpt-oss/` | verified |
| `grok-4` | Grok 4 | xAI | false | 2025-07 | — | Proprietary API | — | `https://x.ai/news/grok-4` | verified |
| `llama-3-3-70b` | Llama 3.3 70B | Meta | true | 2024-12 | 70B | Llama 3.3 Community License | 48 GB | `https://huggingface.co/meta-llama/Llama-3.3-70B-Instruct` | verified |
| `medgemma-27b` | MedGemma 27B | Google Health AI | true | 2025-05 | 27B | Health AI Developer Foundations Terms | 24 GB | `https://research.google/blog/medgemma-our-most-capable-open-models-for-health-ai-development/` | verified |
| `o3` | o3 | OpenAI | false | 2025-04 | — | Proprietary API | — | `https://openai.com/index/introducing-o3-and-o4-mini/` | verified |
| `qwen3-235b-a22b` | Qwen3-235B-A22B | Alibaba Qwen | true | 2025-04 | 235B | Apache-2.0 | — | `https://huggingface.co/Qwen/Qwen3-235B-A22B` | verified |
