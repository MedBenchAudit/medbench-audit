import bibtexCatalogRaw from '../../public/api/v3/bibtex_catalog.json';
import claimsVsReplicationsRaw from '../../public/api/v3/claims_vs_replications.json';
import coverageGapsRaw from '../../public/api/v3/coverage_gaps.json';
import decisionInputsRaw from '../../public/api/v3/decision_inputs.json';
import dqReportRaw from '../../public/api/v3/dq_report.json';
import frontierVelocityRaw from '../../public/api/v3/frontier_velocity.json';
import v3IndexRaw from '../../public/api/v3/index.json';
import judgeBiasAuditRaw from '../../public/api/v3/judge_bias_audit.json';
import snapshotDiffRaw from '../../public/api/v3/snapshot_diff.json';
import upgradeRegressionsRaw from '../../public/api/v3/upgrade_regressions.json';
import workflowOpenClosedGapsRaw from '../../public/api/v3/workflow_open_vs_closed_gaps.json';
import type {
  BibtexCatalogV3,
  ClaimsVsReplicationsV3,
  CoverageGapsV3,
  DecisionInputsV3,
  DqReportV3,
  FrontierVelocityV3,
  JudgeBiasAuditV3,
  PublicationDqSummary,
  SnapshotDiffV3,
  UpgradeRegressionsV3,
  V3IndexManifest,
  WorkflowOpenClosedGapsV3,
} from './types';

export const decisionInputsV3 = decisionInputsRaw as unknown as DecisionInputsV3;
export const dqReportV3 = dqReportRaw as unknown as DqReportV3;
export const claimsVsReplicationsV3 =
  claimsVsReplicationsRaw as unknown as ClaimsVsReplicationsV3;
export const bibtexCatalogV3 = bibtexCatalogRaw as unknown as BibtexCatalogV3;
export const v3Index = v3IndexRaw as unknown as V3IndexManifest;
export const judgeBiasAuditV3 = judgeBiasAuditRaw as unknown as JudgeBiasAuditV3;
export const upgradeRegressionsV3 = upgradeRegressionsRaw as unknown as UpgradeRegressionsV3;
export const workflowOpenClosedGapsV3 =
  workflowOpenClosedGapsRaw as unknown as WorkflowOpenClosedGapsV3;
export const coverageGapsV3 = coverageGapsRaw as unknown as CoverageGapsV3;
export const frontierVelocityV3 = frontierVelocityRaw as unknown as FrontierVelocityV3;
export const snapshotDiffV3 = snapshotDiffRaw as unknown as SnapshotDiffV3;

export function buildPublicationDqSummary(): PublicationDqSummary {
  const tierAbCount =
    (dqReportV3.evidence_tier_distribution.A ?? 0) +
    (dqReportV3.evidence_tier_distribution.B ?? 0);
  const nScores = dqReportV3.table_row_counts.fact_scores ?? 0;
  const tierAbPct = nScores > 0 ? Number(((tierAbCount / nScores) * 100).toFixed(1)) : 0;
  return {
    engineVersion: v3Index.engine_version,
    liveBuildVersion: v3Index.live_build_version ?? v3Index.engine_version,
    latestZenodoArchive: v3Index.latest_zenodo_archive,
    nBenchmarks:
      dqReportV3.summary_counts?.active_benchmarks_total ??
      dqReportV3.table_row_counts.dim_benchmarks ??
      0,
    nScoredBenchmarks: dqReportV3.summary_counts?.scored_benchmarks_count,
    nModels:
      dqReportV3.summary_counts?.models_total ?? dqReportV3.table_row_counts.dim_models ?? 0,
    nScores,
    nCanonicalPairs: dqReportV3.summary_counts?.canonical_pairs_total,
    tierAbCount,
    tierAbPct,
  };
}
