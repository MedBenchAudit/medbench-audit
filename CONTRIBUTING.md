# Contributing to MedBench Audit

Thank you for helping audit clinical AI benchmarks! All registry data lives in human-readable YAML files under `registry/` and is licensed under **CC-BY-4.0**.

## Adding a New Benchmark Audit

1. Scaffold a valid draft YAML file using the CLI:
   ```bash
   uv run python -m engine.cli new-audit my-benchmark-slug --name "My Benchmark"
   ```
2. Fill in the metadata, 6-axis scores, rationales (≥20 characters each), and clickable `evidence_urls`.
   - **Anti-hallucination rule:** Never guess DOIs, arXiv IDs, κ/ICC values, or SOTA numbers. Use `"TODO_VERIFY"` for unknown URLs/strings and `null` for unknown numbers, and set `verification_status: "needs_verification"` until verified against primary sources.
3. Validate and rebuild locally:
   ```bash
   uv run python -m engine.cli validate
   uv run python -m engine.cli build
   uv run pytest -v
   ```
4. Open a Pull Request describing the primary sources checked and disclosing any conflicts of interest per [CONFLICT_OF_INTEREST.md](CONFLICT_OF_INTEREST.md).

## Strict Verification Mode

CI supports `python -m engine.cli validate --strict`, which rejects any `verification_status: "needs_verification"` or `"TODO_VERIFY"` entry. Contributors verifying draft records should attach primary source URLs (papers, official repos, or independent harness logs) and update `verification_status` to `"verified"` once confirmed.

## Disputing an Audit

If you believe an axis score, veto flag, or saturation threshold is inaccurate, open an issue using the **Dispute Audit** template (`.github/ISSUE_TEMPLATE/dispute_audit.yml`) with verifiable evidence URLs.
