import { useEffect, useState } from 'react';

interface IrtPayload {
  schema_version: string;
  irt_1pl_map: {
    status: string;
    placed_count: number;
    unplaced_count: number;
    spearman_vs_bt_v2: number | null;
    median_theta_se: number | null;
    effective_n_cap: number;
  };
  mnar_sensitivity_summary: {
    n_models: number;
    median_band_width_pp: number | null;
  };
  contamination_did: {
    status: string;
    n_prospective: number;
    n_retrospective: number;
    lift_pp: number | null;
    mde_80_pp: number | null;
  };
}

interface TelemetryPayload {
  schema_version: string;
  table_row_counts: Record<string, number>;
  judge_calibration_status_counts: Record<string, number>;
  kotte_verdicts: Record<string, Record<string, number>>;
  unbiased_pass_k_reference: {
    n: number;
    c: number;
    k: number;
    pass_pow_k_unbiased: number;
    plugin_pass_pow_k: number;
    plugin_inflation_ratio: number | null;
  };
  human_ai_trials: Array<{
    trial_id: string;
    study_name: string;
    year: number;
    design: string;
    identifier: string;
    source_url: string;
  }>;
  quarantine_note: string;
}

export default function Sprint3AtlasLab() {
  const [irt, setIrt] = useState<IrtPayload | null>(null);
  const [telem, setTelem] = useState<TelemetryPayload | null>(null);

  useEffect(() => {
    fetch('/api/v3/irt_rasch.json')
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => setIrt(j))
      .catch(() => {});
    fetch('/api/v3/sprint3_telemetry.json')
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => setTelem(j))
      .catch(() => {});
  }, []);

  if (!irt || !telem) return null;
  const k05 = telem.kotte_verdicts['alpha_0.05'] ?? {};
  const k10 = telem.kotte_verdicts['alpha_0.10'] ?? {};

  return (
    <section
      data-testid="sprint3-atlas-lab"
      className="mt-8 space-y-5 rounded-2xl border border-[#DCE5E6] bg-white/90 p-5 sm:p-6 dark:border-slate-800 dark:bg-[#0B151E]/90"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-[#076E64] dark:text-[#2EE6C5]">
            Sprint 3 Statistical &amp; Telemetry Lab · v{irt.schema_version}
          </p>
          <h2 className="font-display text-lg font-extrabold text-[#08131A] sm:text-xl dark:text-white">
            1PL MAP-IRT, Kotte Risk Control, Judge Calibration &amp; Human-AI Trials
          </h2>
        </div>
        <a
          href="/workbench/"
          className="inline-flex min-h-[36px] items-center rounded-lg border border-[#0A8A7E]/30 px-3 text-xs font-bold text-[#076E64] no-underline hover:border-[#0A8A7E] dark:border-[#2EE6C5]/35 dark:text-[#2EE6C5]"
        >
          Query in DuckDB Workbench →
        </a>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <div className="min-w-0 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 dark:border-slate-800 dark:bg-[#0F1D2A]">
          <p className="text-xs font-bold text-[#08131A] dark:text-white">1PL MAP-IRT (Observed Only)</p>
          <p className="tnum mt-2 font-display text-2xl font-extrabold text-[#076E64] dark:text-[#2EE6C5]">
            ρ = {irt.irt_1pl_map.spearman_vs_bt_v2?.toFixed(4) ?? '—'}
          </p>
          <p className="mt-1 text-xs text-[#475569] dark:text-slate-400">
            vs. Bradley-Terry v2 · {irt.irt_1pl_map.placed_count} placed /{' '}
            {irt.irt_1pl_map.unplaced_count} UNPLACED · median SE{' '}
            {irt.irt_1pl_map.median_theta_se?.toFixed(3) ?? '—'}
          </p>
          <p className="mt-2 text-[11px] text-[#5A6F7B] dark:text-slate-400">
            MNAR median band: {irt.mnar_sensitivity_summary.median_band_width_pp?.toFixed(1) ?? '—'} pp ·
            Contamination DiD: <span className="font-mono">{irt.contamination_did.status}</span>
          </p>
        </div>

        <div className="min-w-0 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 dark:border-slate-800 dark:bg-[#0F1D2A]">
          <p className="text-xs font-bold text-[#08131A] dark:text-white">Kotte Deferral Feasibility</p>
          <div className="tnum mt-2 space-y-1 text-xs text-[#3D515C] dark:text-slate-300">
            <p>
              <strong>α=0.05:</strong> {k05.ANSWERING_ALL_MEETS_ALPHA ?? 0} pass ·{' '}
              {k05.NEEDS_ITEM_CALIBRATION ?? 0} calibrate · {k05.PROVABLY_IMPOSSIBLE ?? 0} impossible
            </p>
            <p>
              <strong>α=0.10:</strong> {k10.ANSWERING_ALL_MEETS_ALPHA ?? 0} pass ·{' '}
              {k10.NEEDS_ITEM_CALIBRATION ?? 0} calibrate · {k10.PROVABLY_IMPOSSIBLE ?? 0} impossible
            </p>
          </div>
          <p className="mt-2 text-[11px] text-[#5A6F7B] dark:text-slate-400">
            Unbiased pass^{telem.unbiased_pass_k_reference.k} (n={telem.unbiased_pass_k_reference.n}, c=
            {telem.unbiased_pass_k_reference.c}): {telem.unbiased_pass_k_reference.pass_pow_k_unbiased.toFixed(3)}{' '}
            vs. {telem.unbiased_pass_k_reference.plugin_pass_pow_k.toFixed(3)} plug-in (
            {telem.unbiased_pass_k_reference.plugin_inflation_ratio?.toFixed(2)}×)
          </p>
        </div>

        <div className="min-w-0 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 dark:border-slate-800 dark:bg-[#0F1D2A]">
          <p className="text-xs font-bold text-[#08131A] dark:text-white">Judge Calibration &amp; Trials</p>
          <p className="tnum mt-2 text-xs text-[#3D515C] dark:text-slate-300">
            {telem.table_row_counts.fact_judge_calibration ?? 0} LLM-judged suites audited (
            {telem.judge_calibration_status_counts.UNCALIBRATED_JUDGE_OBSERVED ?? 0}{' '}
            <span className="font-mono">UNCALIBRATED_JUDGE_OBSERVED</span>)
          </p>
          <p className="tnum mt-1 text-xs text-[#3D515C] dark:text-slate-300">
            {telem.table_row_counts.fact_item_telemetry ?? 0} telemetry ·{' '}
            {telem.table_row_counts.fact_safety_and_process ?? 0} safety/process ·{' '}
            {telem.table_row_counts.fact_human_ai_trials ?? 0} RCT teaming rows
          </p>
          <p className="mt-2 text-[11px] text-[#5A6F7B] dark:text-slate-400">
            {telem.quarantine_note}
          </p>
        </div>
      </div>

      <div className="w-full max-w-full overflow-x-auto">
        <table className="w-full min-w-[560px] text-left text-xs">
          <thead>
            <tr className="border-b border-[#DCE5E6] text-[11px] uppercase tracking-wider text-[#5A6F7B] dark:border-slate-800 dark:text-slate-400">
              <th className="py-2 pr-3">Quarantined Human-AI Trial</th>
              <th className="py-2 pr-3">Year</th>
              <th className="py-2 pr-3">Design</th>
              <th className="py-2">Primary Source</th>
            </tr>
          </thead>
          <tbody>
            {telem.human_ai_trials.map((t) => (
              <tr
                key={t.trial_id}
                className="border-b border-[#EEF2F6] text-[#3D515C] dark:border-slate-800/70 dark:text-slate-300"
              >
                <td className="py-2 pr-3 font-semibold text-[#08131A] dark:text-white">
                  {t.study_name}
                </td>
                <td className="tnum py-2 pr-3">{t.year}</td>
                <td className="py-2 pr-3 font-mono text-[11px]">{t.design}</td>
                <td className="py-2">
                  <a
                    href={t.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-mono text-[#076E64] underline dark:text-[#2EE6C5]"
                  >
                    {t.identifier}
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
