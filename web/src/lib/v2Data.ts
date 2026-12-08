import auditLockfileRaw from '../../public/api/v2/audit-snapshot.lock.json';
import benchmarksV2Raw from '../../public/api/v2/benchmarks.json';
import discrepanciesV2Raw from '../../public/api/v2/discrepancies.json';
import disputesV2Raw from '../../public/api/v2/disputes.json';
import modelsV2Raw from '../../public/api/v2/models.json';
import scoresV2Raw from '../../public/api/v2/scores.json';
import stabilityV2Raw from '../../public/api/v2/stability.json';
import trueIndexV2Raw from '../../public/api/v2/true_index.json';
import v1VsV2DiffRaw from '../../public/api/v2/v1_vs_v2_diff.json';
import type {
  AuditLockfileV2,
  BenchmarkEntry,
  DiscrepancyEntry,
  DisputeRecordEntry,
  ModelV2Entry,
  ScoreV2Entry,
  StabilityReportV2,
  TrueIndexV2Report,
  V1VsV2DiffReport,
} from './types';

export const trueIndexV2 = trueIndexV2Raw as unknown as TrueIndexV2Report;
export const stabilityV2 = stabilityV2Raw as unknown as StabilityReportV2;
export const v1VsV2Diff = v1VsV2DiffRaw as unknown as V1VsV2DiffReport;
export const benchmarksV2 = benchmarksV2Raw as unknown as BenchmarkEntry[];
export const modelsV2 = modelsV2Raw as unknown as ModelV2Entry[];
export const scoresV2 = scoresV2Raw as unknown as ScoreV2Entry[];
export const discrepanciesV2 = discrepanciesV2Raw as unknown as DiscrepancyEntry[];
export const disputesV2 = disputesV2Raw as unknown as DisputeRecordEntry[];
export const auditLockfileV2 = auditLockfileRaw as unknown as AuditLockfileV2;
