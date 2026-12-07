# MedBench Audit — Batch 3 Live HTTP Probe Report (2026-12-07)

All URLs below were probed read-only directly against live origins prior to updating YAML registry files. No unverified URLs, licenses, or scores were written.

---

## 1. Benchmark Primary-Source Probe Results

| Benchmark (`slug`) | Probed URL(s) | HTTP Status | Verified Metadata & SOTA Findings |
|---|---|---|---|
| `healthbench-professional` | `https://arxiv.org/abs/2604.27470` | **200** | Title: *HealthBench Professional: Evaluating Large Language Models on Real Clinician Chats* (2026-04-30; Rebecca Soskin Hicks et al.). CC-BY-4.0 paper. Batch 3 SOTA: **Claude Fable 5.2 (68.1%)** `#1` Artificial Analysis. |
| `physicianbench` | `https://arxiv.org/abs/2605.02240`, `https://healthrex.github.io/PhysicianBench/`, `https://github.com/HealthRex/PhysicianBench` | **200** | Title: *PhysicianBench: Evaluating LLM Agents in Real-World EHR Environments* (2026-05-04; Ruoqi Liu et al.). GitHub repo verified **Apache-2.0**. Paper Table 2 / Section 3 SOTA: **GPT-5.5 46.3% pass@1** (+14.6pp over Claude Opus 4.6 `31.7%`; top open-source DeepSeek V4-Pro `18.7%`). |
| `healthadminbench` | `https://leaderboard.steel.dev/leaderboards/healthadminbench/`, `https://arxiv.org/abs/2604.09937`, `https://github.com/som-shahlab/health-admin-bench` | **200** | Paper *HealthAdminBench: Evaluating Computer-Use Agents on Healthcare Administration Tasks* (2026-04-10; Suhana Bedi et al.). GitHub repo verified **Apache-2.0**. Batch 3 live SOTA: **Claude Opus 5.5 (54.6%)**. |
| `shanghai-medbench-v5` | `https://arxiv.org/abs/2606.24155`, HTML `https://arxiv.org/html/2606.24155` | **200** | Title: *MedBench v5: A Dynamic, Process-Oriented, and Hallucination-Aware Benchmark for Clinical Multimodal Models* (2026-06-23; Jinru Ding et al.). Paper Table 2 (CCR-LLM macro-average): **Claude Opus 4.7 (69.16%)**; CCR-Multimodal leader Doubao-Seed-2.0-pro (`51.65%`); CCR-Agent leader Claude Opus 4.7 (`96.66%`). |
| `dayjob-healthcare` | `https://arxiv.org/abs/2610.01306` | **200** | Title: *DAYJOB: A Benchmark for Long-Horizon Professional Work* (2026-10-01; Stephanie Finley et al.; 50 healthcare + 80 finance containerized Harbor tasks). Batch 3 SOTA: **Claude Opus 5.5 (25.2% all-pass)**. |
| `mlcr-aa` | `https://artificialanalysis.ai/evaluations/mlcr-aa` | **200** | Private held-out benchmark from Wisedocs + Artificial Analysis. Batch 3 SOTA: **Claude Fable 5.2 (43.9% pass rate)**. |
| `medcalc-bench` | `https://arxiv.org/abs/2406.12036`, HTML `https://arxiv.org/html/2406.12036` | **200** | Paper Table 2 verified baseline SOTA: **GPT-4 One-Shot CoT (50.91%)** vs Llama 3 70B (39.45%) and GPT-4 Zero-Shot CoT (37.92%). |
| `med-halt` | `https://arxiv.org/abs/2307.15343`, HTML `https://arxiv.org/html/2307.15343` | **200** | Paper Table 3 & Section 6 verified baseline SOTA: **Falcon 40B (42.46% average accuracy across all IR memory tasks)**; Reasoning FCT leader Llama-2 70B (`42.21%`). |

---

## 2. 2026 Frontier Model URL & License Probe Results (10/10 Verified HTTP 200)

| Model ID | Verified `homepage_url` (HTTP 200) | Verified `source_url` (HTTP 200) | License & Probe Notes |
|---|---|---|---|
| `claude-fable-5-2` | `https://www.anthropic.com/claude/fable` | `https://www.anthropic.com/claude-fable-and-mythos-5-2` | Proprietary API; both Anthropic pages HTTP 200 (*Introducing Claude Fable 5.2 and Claude Mythos 5.2*). |
| `claude-opus-5-5` | `https://www.anthropic.com/claude-opus-5-5` | `https://www.anthropic.com/claude-opus-5-5-system-card` | Proprietary API; launch page & system card both HTTP 200. |
| `claude-sonnet-5-5` | `https://www.anthropic.com/claude-sonnet-5-5` | `https://www.anthropic.com/claude-sonnet-5-5` | Proprietary API; official Anthropic launch page HTTP 200. |
| `gpt-6-2-astra` | `https://developers.openai.com/api/docs/models/gpt-6.2-astra` | `https://deploymentsafety.openai.com/gpt-6-2-astra-sol` | Proprietary API; OpenAI API model page & Deployment Safety Hub System Card both HTTP 200. |
| `gemini-4-neon` | `https://deepmind.google/models/model-cards/gemini-4-neon/` | `https://blog.google/intl/en-in/products/introducing-gemini-4-neon/` | Proprietary API; Google DeepMind Model Card & Google announcement post both HTTP 200. |
| `medgemma-2-26b-moe` | `https://huggingface.co/google/medgemma-2-26B-A4B-it` | `https://huggingface.co/collections/google/medgemma-2` | Google Health AI Developer Foundations Terms (`license:other`, 25.8B safetensors, created 2026-12-01). Repo page & HF collection HTTP 200; raw gated `README.md` returns HTTP 401 without HF auth token. |
| `medgemma-2-e4b` | `https://huggingface.co/google/medgemma-2-E4B-it` | `https://huggingface.co/collections/google/medgemma-2` | Google Health AI Developer Foundations Terms (`license:other`, created 2026-12-01). Repo page & HF collection HTTP 200; raw gated `README.md` returns HTTP 401 without HF auth token. |
| `deepseek-v4-1-flash` | `https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash` | `https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash` | Verified **MIT** license (`license:mit`), 552B total MoE params, created `2026-09-10` via HF API HTTP 200. |
| `muse-spark-open` | `https://dev.meta.ai/docs/muse-spark-open` | `https://dev.meta.ai/docs/muse-spark-open` | Meta Model API docs HTTP 200 (816B total / 42B active MoE). Note: `huggingface.co/meta-llama/Muse-Spark-Open` and `facebook/Muse-Spark-Open` return HTTP 401/gated; `ai.meta.com/research/` returns HTTP 400 to scripted bots. |
| `inkling-2-small` | `https://huggingface.co/thinkingmachines/Inkling-2-Small` | `https://huggingface.co/thinkingmachines/Inkling-2-Small` | Verified **Apache-2.0** license (`license:apache-2.0`), 594B total params, Thinking Machines Lab, created `2026-11-04` via HF API HTTP 200. |

---

## 3. Extra Extracted 2026 Paper Scores (Staged for Future Model Additions)

The active registry contains the 22 models listed in `registry/models/*.yaml`. The live arXiv HTML tables for `physicianbench` and `shanghai-medbench-v5` also report primary-source scores for additional models not yet registered in `registry/models/` (not auto-imported to preserve registry schema integrity):

- **From `PhysicianBench` (`arXiv:2605.02240` Section 3 / Table 2, Pass@1 %):**
  - `GPT-5.5`: `46.3%`
  - `Claude Opus 4.6`: `31.7%`
  - `DeepSeek V4-Pro`: `18.7%`
- **From `MedBench v5` (`arXiv:2606.24155` Table 2, CCR-LLM / CCR-Multimodal / CCR-Agent macro-average %):**
  - `Claude Opus 4.7`: `69.16` / `47.98` / `96.66`
  - `Qwen3.7-Max-Preview`: `68.72` / `–` / `95.74`
  - `Gemini-3.1-Pro-Preview`: `68.61` / `–` / `94.42`
  - `Kimi-K2.6`: `68.19` / `46.40` / `96.49`
  - `GLM-5.1`: `67.70` / `42.35` / `94.89`
  - `GPT-5.5`: `67.37` / `50.07` / `95.09`
  - `Grok-4.20 Beta`: `66.87` / `35.09` / `94.60`
  - `Doubao-Seed-2.0-pro`: `66.56` / `51.65` / `92.44`
  - `DeepSeek-V4-Pro`: `65.86` / `41.18` / `93.12`
  - `MedGemma 1.5`: `43.94` / `28.05` / `72.93`
