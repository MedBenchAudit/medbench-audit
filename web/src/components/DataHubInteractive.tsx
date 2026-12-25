import { safeCopyText } from '../lib/clipboard';
import { useState } from 'react';
import { Check, Copy, Database, ExternalLink, FileCode2, ShieldAlert } from 'lucide-react';
import type {
  CoverageGapsV3,
  DqReportV3,
  JudgeBiasAuditV3,
  SnapshotDiffV3,
  UpgradeRegressionsV3,
  V3IndexManifest,
  WorkflowOpenClosedGapsV3,
} from '../lib/types';

interface DataHubProps {
  v3Index: V3IndexManifest;
  dqReport: DqReportV3;
  snapshotDiff: SnapshotDiffV3;
  judgeAudit: JudgeBiasAuditV3;
  upgradeRegressions: UpgradeRegressionsV3;
  workflowGaps: WorkflowOpenClosedGapsV3;
  coverageGaps: CoverageGapsV3;
}

const DUCKDB_SNIPPET = `CREATE OR REPLACE VIEW dim_models AS SELECT * FROM read_parquet('https://medbenchaudit.org/api/v3/warehouse/dim_models.parquet');
CREATE OR REPLACE VIEW dim_benchmarks AS SELECT * FROM read_parquet('https://medbenchaudit.org/api/v3/warehouse/dim_benchmarks.parquet');
CREATE OR REPLACE VIEW fact_scores AS SELECT * FROM read_parquet('https://medbenchaudit.org/api/v3/warehouse/fact_scores.parquet');

SELECT m.model_id, m.model_segment, ROUND(AVG(s.raw_score), 2) AS clean_mean, COUNT(*) AS n_clean
FROM fact_scores s
JOIN dim_models m USING (model_id)
JOIN dim_benchmarks b USING (benchmark_slug)
WHERE b.clean_pool = TRUE AND s.evidence_tier IN ('A', 'B')
GROUP BY 1, 2
ORDER BY clean_mean DESC;`;

export default function DataHubInteractive({
  v3Index,
  dqReport,
  snapshotDiff,
  judgeAudit,
  upgradeRegressions,
  workflowGaps,
  coverageGaps,
}: DataHubProps) {
  const [copiedDuck, setCopiedDuck] = useState(false);

  const tables = [
    {
      name: 'dim_models',
      desc: 'Tracked generative LLMs & System One classifiers with HIPAA/ZDR/pinning & lineage',
      rows: dqReport.table_row_counts.dim_models ?? 0,
    },
    {
      name: 'dim_benchmarks',
      desc: 'Active clinical suites with 8-axis rubric, MDE, clinical_domain & equity flags',
      rows: dqReport.table_row_counts.dim_benchmarks ?? 0,
    },
    {
      name: 'fact_scores',
      desc: 'Primary-source evaluations with Wilson CIs, tokens/latency/cost & redistribution_tier',
      rows: dqReport.table_row_counts.fact_scores ?? 0,
    },
    {
      name: 'dim_source',
      desc: 'Provenance receipts, source licenses & redistribution tiers',
      rows: dqReport.table_row_counts.dim_source ?? 0,
    },
    {
      name: 'fact_scores_open',
      desc: 'OPEN_CC_BY redistributable score subset (CC-BY-4.0 / open academic)',
      rows: dqReport.table_row_counts.fact_scores_open ?? 0,
    },
    {
      name: 'fact_scores_index',
      desc: 'ATTRIBUTED_INDEX_ONLY quarantined score rows (silent/restricted TOS)',
      rows: dqReport.table_row_counts.fact_scores_index ?? 0,
    },
    {
      name: 'fact_coverage_gap',
      desc: 'Sparsity accounting ledger with closed missing_reason enum',
      rows: dqReport.table_row_counts.fact_coverage_gap ?? 0,
    },
    {
      name: 'fact_claims_vs_replications',
      desc: 'Vendor-claimed vs. independent replication deltas with 6-class variance tags',
      rows: dqReport.table_row_counts.fact_claims_vs_replications ?? 0,
    },
    {
      name: 'fact_failure_modes',
      desc: 'Clinical harm breakdown across 5 failure classes',
      rows: dqReport.table_row_counts.fact_failure_modes ?? 0,
    },
  ];

  const handleCopyDuck = () => {
    void safeCopyText(DUCKDB_SNIPPET);
    setCopiedDuck(true);
    window.setTimeout(() => setCopiedDuck(false), 2000);
  };

  return (
    <div className="min-w-0 max-w-full space-y-10 overflow-x-hidden">
      {/* 1. Data Quality & Snapshot Diff Strip */}
      <section className="grid min-w-0 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="bento-card min-w-0 rounded-2xl p-4">
          <div className="text-xs font-medium text-[#5A6F7B] dark:text-slate-400">
            Warehouse DQ Gate
          </div>
          <div className="mt-1 font-display text-2xl font-extrabold text-[#059669] dark:text-emerald-400">
            {dqReport.dq_passed ? 'PASSED (100% FK)' : 'CHECK'}
          </div>
          <div className="tnum text-[11px] text-[#3D515C] dark:text-slate-400">
            v{v3Index.engine_version} · Snapshot {dqReport.generated_at}
          </div>
        </div>

        <div className="bento-card min-w-0 rounded-2xl p-4">
          <div className="text-xs font-medium text-[#5A6F7B] dark:text-slate-400">
            Star-Schema Volume
          </div>
          <div className="tnum mt-1 font-display text-2xl font-extrabold text-[#08131A] dark:text-white">
            {dqReport.table_row_counts.fact_scores ?? 0} scores
          </div>
          <div className="tnum text-[11px] text-[#3D515C] dark:text-slate-400">
            {dqReport.table_row_counts.dim_benchmarks ?? 0} suites ·{' '}
            {dqReport.table_row_counts.dim_models ?? 0} models
          </div>
        </div>

        <div className="bento-card min-w-0 rounded-2xl p-4">
          <div className="text-xs font-medium text-[#5A6F7B] dark:text-slate-400">
            Delta vs v{snapshotDiff.baseline_version}
          </div>
          <div className="tnum mt-1 font-display text-2xl font-extrabold text-[#0A8A7E] dark:text-[#2EE6C5]">
            +{snapshotDiff.score_delta} scores
          </div>
          <div className="tnum text-[11px] text-[#3D515C] dark:text-slate-400">
            +{snapshotDiff.benchmarks_added.length} suites · +{snapshotDiff.models_added.length} models
          </div>
        </div>

        <div className="bento-card min-w-0 rounded-2xl p-4">
          <div className="text-xs font-medium text-[#5A6F7B] dark:text-slate-400">
            Evergreen Archive DOI
          </div>
          <a
            href="https://doi.org/10.5281/zenodo.25037360"
            target="_blank"
            rel="noopener noreferrer"
            className="tnum mt-1 inline-flex max-w-full items-center gap-1 break-all font-display text-base font-extrabold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
          >
            10.5281/zenodo.25037360
            <ExternalLink className="h-3.5 w-3.5 shrink-0" />
          </a>
          <div className="break-words text-xs text-[#3D515C] sm:text-[11px] dark:text-slate-400">
            CC-BY-4.0 · Live v{v3Index.live_build_version ?? v3Index.engine_version} · Archive v{v3Index.latest_zenodo_archive?.version ?? '4.0.1'} ({v3Index.latest_zenodo_archive?.version_doi ?? '10.5281/zenodo.25485733'}) · Tree {v3Index.registry_tree_sha256.slice(0, 12)}
          </div>
          <a
            href="/api/v3/croissant.json"
            className="mt-2 inline-flex max-w-full items-center gap-1 rounded-lg border border-[#0A8A7E]/30 bg-[#E6F7F5]/60 px-2.5 py-1 text-[11px] font-bold text-[#076E64] no-underline hover:border-[#0A8A7E] dark:border-[#2EE6C5]/35 dark:bg-teal-950/30 dark:text-[#2EE6C5]"
          >
            MLCommons Croissant 1.0 + RAI (croissant.json)
            <ExternalLink className="h-3 w-3 shrink-0" />
          </a>
        </div>
      </section>

      {dqReport.column_completeness?.fact_scores && (
        <section data-testid="schema-fill-rate-disclosure" className="glass-card min-w-0 rounded-2xl p-4 text-xs">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <span className="font-bold text-[#08131A] dark:text-white">
              Schema Fill-Rate Disclosure (
              <code className="rounded bg-slate-200/70 px-1.5 py-0.5 font-mono text-[0.9em] dark:bg-slate-800/80">
                fact_scores
              </code>
              , N = {dqReport.table_row_counts.fact_scores ?? 0})
            </span>
            <span className="text-xs text-[#5A6F7B] sm:text-[11px] dark:text-slate-400">
              Sparse instrumentation columns remain explicit{' '}
              <code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-[0.9em] dark:bg-slate-800/80">
                null
              </code>{' '}
              when unpublished by primary sources.
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            {(
              [
                'ece',
                'brier_score',
                'pass_k_reliability',
                'option_rotation_flip_pct',
                'protocol_thinking_enabled',
                'protocol_quantization',
              ] as const
            ).map((col) => {
              const entry = dqReport.column_completeness?.fact_scores?.[col];
              if (!entry) return null;
              return (
                <span
                  key={col}
                  className="tnum rounded-lg border border-[#DCE5E6] bg-white px-2.5 py-1 font-mono text-[11px] text-[#3D515C] dark:border-white/10 dark:bg-[#0C1620] dark:text-slate-300"
                >
                  {col}: {entry.non_null_count}/{entry.total_rows} ({entry.fill_pct.toFixed(1)}%)
                </span>
              );
            })}
          </div>
        </section>
      )}

      {/* 2. Star-Schema Parquet / CSV Tables */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-xl font-extrabold text-[#08131A] dark:text-white">
              Star-Schema Warehouse Tables (Parquet &amp; CSV)
            </h2>
            <p className="text-xs text-[#3D515C] dark:text-slate-400">
              Served statically over Cloudflare CDN with canonical deterministic sorting and Snappy compression.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 text-xs font-semibold">
            <a
              href="/api/v3/openapi.json"
              className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5E6] bg-white px-3 py-1.5 text-[#08131A] no-underline hover:border-[#0A8A7E] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200"
            >
              <FileCode2 className="h-3.5 w-3.5" />
              OpenAPI 3.1
            </a>
            <a
              href="/api/"
              className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5E6] bg-white px-3 py-1.5 text-[#08131A] no-underline hover:border-[#0A8A7E] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200"
            >
              <Database className="h-3.5 w-3.5" />
              Legacy v1/v2 Explorer
            </a>
          </div>
        </div>

        <div className="grid min-w-0 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {tables.map((t) => (
            <div key={t.name} className="glass-card flex min-w-0 flex-col justify-between gap-3 rounded-2xl p-4">
              <div className="space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <code className="font-mono text-sm font-bold text-[#076E64] dark:text-[#2EE6C5]">
                    {t.name}
                  </code>
                  <span className="tnum rounded-full bg-[#F1F5F9] px-2 py-0.5 text-[11px] font-semibold text-[#334155] dark:bg-slate-800 dark:text-slate-300">
                    {t.rows} rows
                  </span>
                </div>
                <p className="text-xs text-[#3D515C] dark:text-slate-400">{t.desc}</p>
              </div>
              <div className="flex gap-2 text-xs font-semibold">
                <a
                  href={`/api/v3/warehouse/${t.name}.parquet`}
                  className="inline-flex min-h-[44px] items-center rounded-lg bg-[#0A8A7E] px-3 py-1.5 text-white no-underline hover:bg-[#076E64] sm:min-h-[34px] dark:bg-[#2EE6C5] dark:text-[#061319]"
                >
                  .parquet
                </a>
                <a
                  href={`/api/v3/warehouse/${t.name}.csv`}
                  className="inline-flex min-h-[44px] items-center rounded-lg border border-[#DCE5E6] px-3 py-1.5 text-[#08131A] no-underline hover:border-[#0A8A7E] sm:min-h-[34px] dark:border-white/15 dark:text-slate-200"
                >
                  .csv
                </a>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 3. DuckDB / dbt / Snowflake / BigQuery Manifests */}
      <section className="glass-card min-w-0 space-y-3 rounded-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-lg font-extrabold text-[#08131A] dark:text-white">
              Zero-Setup SQL &amp; dbt Manifests
            </h2>
            <p className="text-xs text-[#3D515C] dark:text-slate-400">
              Query remote Parquet tables directly in DuckDB or import DDL into dbt, Snowflake, or BigQuery.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 text-xs font-semibold">
            <a
              href="/api/v3/manifests/duckdb_init.sql"
              className="rounded-lg border border-[#DCE5E6] px-2.5 py-1 text-[#08131A] no-underline dark:border-white/15 dark:text-slate-200"
            >
              duckdb_init.sql
            </a>
            <a
              href="/api/v3/manifests/dbt_sources.yml"
              className="rounded-lg border border-[#DCE5E6] px-2.5 py-1 text-[#08131A] no-underline dark:border-white/15 dark:text-slate-200"
            >
              dbt_sources.yml
            </a>
            <a
              href="/api/v3/manifests/snowflake_ddl.sql"
              className="rounded-lg border border-[#DCE5E6] px-2.5 py-1 text-[#08131A] no-underline dark:border-white/15 dark:text-slate-200"
            >
              snowflake_ddl.sql
            </a>
            <a
              href="/api/v3/manifests/bigquery_ddl.sql"
              className="rounded-lg border border-[#DCE5E6] px-2.5 py-1 text-[#08131A] no-underline dark:border-white/15 dark:text-slate-200"
            >
              bigquery_ddl.sql
            </a>
            <a
              href="/api/v3/reproducibility/medbench_audit_v3_reproduce.ipynb"
              download
              className="rounded-lg border border-[#0A8A7E]/40 bg-[#0A8A7E]/10 px-2.5 py-1 text-[#076E64] no-underline hover:bg-[#0A8A7E]/20 dark:border-[#2EE6C5]/40 dark:bg-[#2EE6C5]/10 dark:text-[#2EE6C5]"
            >
              reproduce.ipynb
            </a>
            <a
              href="/api/v3/reproducibility/medbench_audit_v3_reproduce.R"
              download
              className="rounded-lg border border-[#0A8A7E]/40 bg-[#0A8A7E]/10 px-2.5 py-1 text-[#076E64] no-underline hover:bg-[#0A8A7E]/20 dark:border-[#2EE6C5]/40 dark:bg-[#2EE6C5]/10 dark:text-[#2EE6C5]"
            >
              reproduce.R
            </a>
            <a
              href="/workbench/"
              className="rounded-lg bg-[#0A8A7E] px-2.5 py-1 text-white no-underline hover:bg-[#076E64] dark:bg-[#2EE6C5] dark:text-[#061319]"
            >
              /workbench/ SQL Lab
            </a>
            <button
              type="button"
              onClick={handleCopyDuck}
              className="inline-flex items-center gap-1 rounded-lg bg-[#08131A] px-3 py-1 text-white dark:bg-white dark:text-[#08131A]"
            >
              {copiedDuck ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
              {copiedDuck ? 'Copied!' : 'Copy DuckDB SQL'}
            </button>
          </div>
        </div>
        <pre className="w-full max-w-full overflow-x-auto rounded-xl bg-[#0B1218] p-3.5 text-xs leading-relaxed text-slate-200">
          {DUCKDB_SNIPPET}
        </pre>
      </section>

      {/* 4. Clinical Forensics Summary Cards (#forensics) */}
      <section id="forensics" data-testid="forensics-summary-section" className="space-y-4">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-5 w-5 text-[#0A8A7E] dark:text-[#2EE6C5]" />
          <h2 className="font-display text-xl font-extrabold text-[#08131A] dark:text-white">
            Clinical Forensics &amp; Integrity Signals
          </h2>
        </div>

        <div className="grid min-w-0 gap-4 lg:grid-cols-2">
          {/* Upgrade Regressions */}
          <div className="glass-card min-w-0 space-y-3 rounded-2xl p-5">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-[#08131A] dark:text-white">
                Lineage Upgrade Regressions ({upgradeRegressions.regression_count} /{' '}
                {upgradeRegressions.pair_count} pairs)
              </h3>
              <a
                href="/api/v3/upgrade_regressions.json"
                className="text-xs font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
              >
                JSON →
              </a>
            </div>
            <div className="space-y-2 text-xs">
              {upgradeRegressions.comparisons
                .filter((c) => c.regression_flag)
                .slice(0, 5)
                .map((c) => (
                  <div
                    key={`${c.old_model_id}-${c.new_model_id}-${c.benchmark_slug}`}
                    className="flex items-center justify-between gap-2 rounded-lg bg-[#FEF2F2]/70 px-3 py-2 dark:bg-rose-950/30"
                  >
                    <span className="truncate font-medium text-[#08131A] dark:text-slate-200">
                      {c.old_model_name} → {c.new_model_name} ({c.benchmark_name})
                    </span>
                    <span className="tnum shrink-0 font-bold text-[#DC2626] dark:text-rose-400">
                      {c.score_delta_pp.toFixed(1)} pp
                    </span>
                  </div>
                ))}
            </div>
          </div>

          {/* Judge-Provider Exposure */}
          <div className="glass-card min-w-0 space-y-3 rounded-2xl p-5">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-[#08131A] dark:text-white">
                Judge-Provider Conflict Exposure (
                {judgeAudit.global_summary.same_provider_exposure_pct.toFixed(1)}%)
              </h3>
              <a
                href="/api/v3/judge_bias_audit.json"
                className="text-xs font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
              >
                JSON →
              </a>
            </div>
            <p className="text-xs text-[#3D515C] dark:text-slate-400">
              {judgeAudit.global_summary.same_provider_count} of{' '}
              {judgeAudit.global_summary.llm_judged_count} LLM-judged runs share a provider with the evaluated model.
            </p>
            <div className="space-y-2 text-xs">
              {judgeAudit.by_benchmark.slice(0, 4).map((b) => (
                <div
                  key={b.benchmark_slug}
                  className="flex items-center justify-between gap-2 rounded-lg bg-[#F5F8F8] px-3 py-2 dark:bg-[#0C1620]"
                >
                  <span className="truncate font-medium text-[#08131A] dark:text-slate-200">
                    {b.benchmark_name} ({b.judge_providers.join(', ')})
                  </span>
                  <span className="tnum shrink-0 font-semibold text-[#076E64] dark:text-[#2EE6C5]">
                    {b.same_provider_exposure_pct.toFixed(1)}% ({b.same_provider_count}/
                    {b.llm_judged_count})
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Workflow Open-vs-Closed Gaps */}
          <div className="glass-card min-w-0 space-y-3 rounded-2xl p-5">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-[#08131A] dark:text-white">
                Workflow Open-vs-Closed Cliffs (6 Domains)
              </h3>
              <a
                href="/api/v3/workflow_open_vs_closed_gaps.json"
                className="text-xs font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
              >
                JSON →
              </a>
            </div>
            <div className="space-y-2 text-xs">
              {workflowGaps.domains.map((d) => (
                <div
                  key={d.clinical_domain}
                  className="flex items-center justify-between gap-2 rounded-lg bg-[#F5F8F8] px-3 py-2 dark:bg-[#0C1620]"
                >
                  <span className="font-medium capitalize text-[#08131A] dark:text-slate-200">
                    {d.clinical_domain.replace(/_/g, ' ')} ({d.n_benchmarks} suites)
                  </span>
                  <span className="tnum font-bold text-[#08131A] dark:text-white">
                    {d.median_gap_pp !== null
                      ? `${d.median_gap_pp >= 0 ? '+' : ''}${d.median_gap_pp.toFixed(1)} pp`
                      : '—'}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Field White-Space Coverage Gaps */}
          <div className="glass-card min-w-0 space-y-3 rounded-2xl p-5">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-[#08131A] dark:text-white">
                Field White-Space Coverage Gaps ({coverageGaps.white_space_gaps.length})
              </h3>
              <a
                href="/api/v3/coverage_gaps.json"
                className="text-xs font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
              >
                JSON →
              </a>
            </div>
            <div className="space-y-2 text-xs">
              {coverageGaps.white_space_gaps.slice(0, 5).map((g) => (
                <div
                  key={g.gap_id}
                  className="flex items-center justify-between gap-2 rounded-lg bg-[#FFFBEB]/80 px-3 py-2 dark:bg-amber-950/30"
                >
                  <span className="text-[#08131A] dark:text-slate-200">{g.summary}</span>
                  <span className="shrink-0 rounded bg-amber-500/20 px-1.5 py-0.5 text-xs font-bold uppercase text-[#B45309] dark:text-amber-300">
                    {g.severity}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
