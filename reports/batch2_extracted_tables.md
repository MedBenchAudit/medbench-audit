# MedBench Audit — Batch 2 Extracted arXiv Tables (2026-12-06)

> **Read-only extraction for human clinical review.** No Batch 2 scores have been auto-imported into `registry/scores/`.

## 1. MedBench v4 (`shanghai-medbench-v4`) — Section 2 Results
- **Source URL:** https://arxiv.org/html/2511.14439v2 (HTTP `200`)
- **HTML Structure Note:** `2511.14439v2` renders per-task model comparisons as a bar-chart image (`Figure 2`) with no HTML score `<table>`. All exact macro-averaged scores reported in Section 2 (`Results`) are extracted verbatim below:

| Model | MedBench v4 Track | Reported Overall Score | Extraction Notes |
| --- | --- | --- | --- |
| Claude-Sonnet-4-5-20250929 (`claude-sonnet-4-5`) | Base LLM Track (Text) | 62.5 / 100 | Highest overall LLM mean (track mean 54.1/100) |
| Grok4 (`grok-4`) | Base LLM Track (Text) | 60.9 / 100 | #2 overall LLM mean |
| o4-mini (not in active 12 models) | Base LLM Track (Text) | 56.8 / 100 | #3 overall LLM mean |
| GPT-5 (`gpt-5`) | Multimodal Track | 54.9 / 100 | Already in Batch 1 (track mean 47.5/100); LLM-track scalar not printed in prose |
| Gemini 2.5 Pro (`gemini-2-5-pro`) | Multimodal Track | 53.5 / 100 | #2 overall Multimodal mean |
| O4-mini (not in active 12 models) | Multimodal Track | 52.8 / 100 | #3 overall Multimodal mean |
| Claude-Sonnet Agent (`claude-sonnet-4-5`) | Agent Track | 85.3 / 100 | 88.9/100 on safety tasks (agent track mean 79.8/100) |
| Gemini-based Agent (`gemini-2-5-pro`) | Agent Track | 85.1 / 100 | Up to 85.1/100 reported in Section 2 |
| GPT-based Agent (`gpt-5`) | Agent Track | 84.1 / 100 | Up to 84.1/100 reported in Section 2 |
| DeepSeek-R1 (`deepseek-r1`) | All Tracks | Not reported | 0 mentions in 2511.14439v2 (present=False) |
| Qwen3-235B-A22B (`qwen3-235b-a22b`) | All Tracks | Not reported | 0 mentions in 2511.14439v2 (present=False; paper uses Qwen2.5-VL-72B & Qwen2.5-72B judge) |

## 2. MedAgentsBench — Table 3 (Full Test Set, Mean ± Std over 3 Runs)
- **Source URL:** https://arxiv.org/html/2503.07459v3 (HTTP `200`)
- **Important Caveats:** (a) Table 3 evaluates **`o3-mini`**, NOT full `o3`; (b) the `MMLU` column in MedAgentsBench aggregates MMLU medical subsets rather than exclusively `mmlu-professional-medicine`.

| Model | MedQA | PubMedQA | MedMCQA | MedBullets | MMLU | MMLU-Pro | MedExQA | MedXpert-R | MedXpert-U |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| o3-mini | 93.0 ± 0.5 | 79.3 ± 1.9 | 77.5 ± 2.0 | 82.2 ± 1.2 | 93.5 ± 2.2 | 69.7 ± 1.2 | 85.6 ± 1.1 | 34.0 ± 2.0 | 31.8 ± 2.3 |
| DeepSeek-R1 | 91.8 ± 1.0 | 75.7 ± 1.1 | 82.2 ± 2.4 | 78.8 ± 1.8 | 95.3 ± 2.1 | 79.7 ± 2.3 | 86.2 ± 2.1 | 37.4 ± 1.1 | 37.7 ± 1.0 |
| Llama-3.3-70B | 76.8 ± 2.1 | 78.1 ± 0.5 | 71.3 ± 1.3 | 61.2 ± 0.7 | 85.6 ± 2.4 | 61.6 ± 1.5 | 78.9 ± 1.2 | 20.3 ± 2.4 | 22.6 ± 1.5 |

## 3. MedGemma Technical Report — Table 11 (`AgentClinic`) & Bonus Table 3 (Text Benchmarks)
- **Source URL:** https://arxiv.org/html/2507.05201v3 (HTTP `200`)

### Table 11: Performance on AgentClinic Benchmarks (`agentclinic`)

| Model | AgentClinic-MedQA Accuracy(%) | AgentClinic-MIMIC (OOD) Accuracy(%) |
| --- | --- | --- |
| MedGemma 27B | 56.2 | 46.0 |
| Gemma 3 27B | 50.7 | 35.2 |
| DeepSeek R1 ( DeepSeek-AI, 2025 ) | 58.1 | 43.8 |
| Gemini 2.5 Pro | 58.3 | 48.4 |
| o3 | 65.8 | 50.6 |
| Human physician | 54.0 * | N/A |

### Bonus Reference — Table 3: Text-Only Medical Benchmarks (Full `o3`, `Gemini 2.5 Pro`, `DeepSeek R1`)
> Note: Unlike `2503.07459v3`, Table 3 of `2507.05201v3` evaluates **full `o3`**, **`Gemini 2.5 Pro`**, and **`DeepSeek R1`** on exact `MedQA`, `MedMCQA`, `PubMedQA`, and **`MMLU Prof. Medicine`** (unlocking Exam-Maxxing Radar overlap once approved).

| Model | MedQA | MedMCQA | PubMedQA | MMLU Prof. Medicine |
| --- | --- | --- | --- | --- |
| MedGemma 27B (with test-time scaling) | 87.7 | 74.2 | 76.8 | 93.4 |
| Gemma 3 27B | 74.9 | 62.6 | 73.4 | 85.7 |
| DeepSeek R1 ( DeepSeek-AI, 2025 ) | 90.1 | 78.8 | 77.2 | 95.6 |
| Gemini 2.5 Pro | 92.6 | 81.1 | 75.8 | 96.3 |
| o3 | 93.3 | 83.3 | 80.0 | 96.0 |
