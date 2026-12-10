# MedBench Audit Vendor Claims vs. Independent Replications (`registry/claims_vs_replications/`)

Stores verified vendor self-reported / primary-card claims paired with independent replication runs validated against `ClaimVsReplicationRecord` in [`engine/schemas_v3.py`](../../engine/schemas_v3.py).

- Severe divergence flag triggers whenever `|independent_score - self_reported_score| >= 10.0` pp.
- Every URL is strictly verified HTTP 200 with no `TODO_VERIFY` placeholders.
