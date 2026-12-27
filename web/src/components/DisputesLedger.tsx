import { useMemo, useState } from 'react';
import { CheckCircle2, ExternalLink, FileCheck2, GitCommitHorizontal, Scale, Search } from 'lucide-react';
import { REPO_URL } from '../lib/config';
import type { DisputeRecordEntry, DisputeVerdict } from '../lib/types';

interface DisputesLedgerProps {
  disputes: DisputeRecordEntry[];
  benchmarkNames: Record<string, string>;
}

const VERDICT_META: Record<
  DisputeVerdict,
  { label: string; cls: string }
> = {
  accepted_updated: {
    label: 'Accepted & Updated',
    cls: 'border-[#A7F3D0] bg-[#ECFDF5] text-[#059669] dark:border-emerald-500/35 dark:bg-emerald-950/60 dark:text-emerald-300',
  },
  partially_accepted: {
    label: 'Partially Accepted',
    cls: 'border-[#99F6E4] bg-[#F0FDFA] text-[#0F766E] dark:border-teal-500/35 dark:bg-teal-950/60 dark:text-teal-300',
  },
  rejected_with_evidence: {
    label: 'Rejected with Evidence',
    cls: 'border-[#FECACA] bg-[#FEF2F2] text-[#DC2626] dark:border-rose-500/35 dark:bg-rose-950/60 dark:text-rose-300',
  },
  under_review: {
    label: 'Under Review',
    cls: 'border-[#FDE68A] bg-[#FFFBEB] text-[#D97706] dark:border-amber-500/35 dark:bg-amber-950/60 dark:text-amber-300',
  },
};

export default function DisputesLedger({ disputes, benchmarkNames }: DisputesLedgerProps) {
  const [verdictFilter, setVerdictFilter] = useState<'all' | DisputeVerdict>('all');
  const [query, setQuery] = useState('');

  const issueUrl = `${REPO_URL}/issues/new?template=dispute_audit.yml`;

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return disputes.filter((d) => {
      if (verdictFilter !== 'all' && d.verdict !== verdictFilter) return false;
      if (!q) return true;
      return (
        d.dispute_id.toLowerCase().includes(q) ||
        d.target_slug.toLowerCase().includes(q) ||
        (benchmarkNames[d.target_slug] ?? '').toLowerCase().includes(q) ||
        d.raised_by.toLowerCase().includes(q) ||
        d.claim.toLowerCase().includes(q) ||
        d.resolution_summary.toLowerCase().includes(q)
      );
    });
  }, [disputes, verdictFilter, query, benchmarkNames]);

  return (
    <div className="space-y-8">
      <section className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div>
          <h1 className="font-display text-3xl font-extrabold tracking-tight text-[#08131A] sm:text-4xl dark:text-white">
            Public Audit Dispute Ledger
          </h1>
          <p className="mt-1.5 max-w-3xl text-sm text-[#3D515C] sm:text-base dark:text-slate-400">
            Transparent record of formal primary-evidence challenges to axis scores, veto flags,
            saturation dates, and cross-harness discrepancies.
          </p>
        </div>
        <a
          href={issueUrl}
          target="_blank"
          rel="noreferrer"
          className="tactile inline-flex items-center gap-2 self-start rounded-xl bg-[#0A8A7E] px-4 py-2 text-xs font-semibold text-white no-underline hover:bg-[#076E64] dark:bg-[#2EE6C5] dark:text-[#041214] dark:hover:bg-[#1FD0B0]"
        >
          <Scale className="h-4 w-4" />
          Submit Audit Dispute ↗
        </a>
      </section>

      {disputes.length > 0 && (
        <section className="glass-card flex flex-col gap-3 rounded-2xl p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[#5A6F7B] dark:text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter disputes by benchmark, ID, submitter, or rationale…"
              className="w-full rounded-xl border border-[#DCE5E6] bg-[#EDF3F4] py-2 pr-3 pl-9 text-xs text-[#08131A] focus:border-[#0A8A7E] focus:bg-white focus:outline-none dark:border-white/15 dark:bg-[#070F16] dark:text-slate-100"
            />
          </div>
          <div className="flex flex-wrap gap-1.5 text-xs">
            {(
              [
                'all',
                'accepted_updated',
                'partially_accepted',
                'rejected_with_evidence',
                'under_review',
              ] as const
            ).map((v) => (
              <button
                key={v}
                type="button"
                onClick={() => setVerdictFilter(v)}
                className={`rounded-full border px-3 py-1 font-medium ${
                  verdictFilter === v
                    ? 'border-[#0A8A7E] bg-[#0A8A7E] text-white dark:border-[#2EE6C5] dark:bg-[#2EE6C5] dark:text-[#041214]'
                    : 'border-[#DCE5E6] bg-white text-[#3D515C] dark:border-white/15 dark:bg-[#070F16] dark:text-slate-300'
                }`}
              >
                {v === 'all' ? `All (${disputes.length})` : VERDICT_META[v].label}
              </button>
            ))}
          </div>
        </section>
      )}

      {disputes.length === 0 ? (
        <section
          data-testid="disputes-empty-state"
          className="glass-card space-y-5 rounded-2xl p-6 sm:p-8"
        >
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#99F6E4] bg-[#E6F7F5] text-[#076E64] dark:border-[#2EE6C5]/35 dark:bg-teal-950/60 dark:text-[#2EE6C5]">
              <FileCheck2 className="h-5 w-5" />
            </div>
            <div className="space-y-1.5">
              <h2 className="font-display text-xl font-bold text-[#08131A] dark:text-white">
                0 Active or Historical Audit Disputes Logged
              </h2>
              <p className="max-w-2xl text-sm text-[#3D515C] dark:text-slate-400">
                Every score, veto cap, and harness discrepancy in <code className="font-mono">registry/</code>{' '}
                is open to formal primary-evidence challenge. Accepted or rejected challenges are archived permanently under{' '}
                <code className="font-mono">registry/disputes/*.yaml</code> and exposed at{' '}
                <a href="/api/v2/disputes.json" className="font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]">
                  /api/v2/disputes.json
                </a>.
              </p>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-[#DCE5E6] bg-[#F5F8F8]/80 p-4 text-xs dark:border-white/10 dark:bg-[#070F16]">
              <div className="font-bold text-[#08131A] dark:text-white">1. Cite Primary Evidence</div>
              <p className="mt-1 text-[#5A6F7B] dark:text-slate-400">
                File a structured challenge citing peer-reviewed papers, dataset release errata, or reproducible evaluation logs.
              </p>
            </div>
            <div className="rounded-xl border border-[#DCE5E6] bg-[#F5F8F8]/80 p-4 text-xs dark:border-white/10 dark:bg-[#070F16]">
              <div className="font-bold text-[#08131A] dark:text-white">2. Independent Triage</div>
              <p className="mt-1 text-[#5A6F7B] dark:text-slate-400">
                Maintainers verify primary evidence and record conflict-of-interest disclosures with an explicit verdict.
              </p>
            </div>
            <div className="rounded-xl border border-[#DCE5E6] bg-[#F5F8F8]/80 p-4 text-xs dark:border-white/10 dark:bg-[#070F16]">
              <div className="font-bold text-[#08131A] dark:text-white">3. Immutable Ledger</div>
              <p className="mt-1 text-[#5A6F7B] dark:text-slate-400">
                Resolved records enter <code className="font-mono">audit-snapshot.lock.json</code> and recompile Clean Pool metrics deterministically.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <a
              href={issueUrl}
              target="_blank"
              rel="noreferrer"
              className="tactile inline-flex items-center gap-2 rounded-xl border border-[#0A8A7E] bg-[#0A8A7E] px-4 py-2 text-xs font-semibold text-white no-underline hover:bg-[#076E64] dark:border-[#2EE6C5] dark:bg-[#2EE6C5] dark:text-[#041214]"
            >
              Open Challenge via dispute_audit Template ↗
            </a>
            <a
              href="/methodology/"
              className="text-xs font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              Read Audit Methodology &amp; Veto Rules →
            </a>
          </div>
        </section>
      ) : (
        <section className="space-y-4">
          {filtered.map((d) => {
            const vm = VERDICT_META[d.verdict];
            return (
              <article
                key={d.dispute_id}
                data-testid="dispute-card"
                className="glass-card space-y-3 rounded-2xl p-5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="font-mono font-bold text-[#08131A] dark:text-white">
                      {d.dispute_id}
                    </span>
                    <a
                      href={`/benchmarks/${d.target_slug}/`}
                      className="rounded-md border border-[#DCE5E6] bg-[#F5F8F8] px-2 py-0.5 font-semibold text-[#076E64] no-underline hover:underline dark:border-white/15 dark:bg-[#070F16] dark:text-[#2EE6C5]"
                    >
                      {benchmarkNames[d.target_slug] ?? d.target_slug}
                    </a>
                    <span className="tnum text-[#5A6F7B] dark:text-slate-400">
                      Raised by <strong>{d.raised_by}</strong> on {d.raised_date}
                    </span>
                  </div>
                  <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${vm.cls}`}>
                    <CheckCircle2 className="h-3 w-3" />
                    {vm.label}
                  </span>
                </div>

                <p className="break-words [overflow-wrap:anywhere] text-sm font-medium text-[#08131A] dark:text-slate-100">{d.claim}</p>
                <p className="break-words [overflow-wrap:anywhere] text-xs text-[#3D515C] dark:text-slate-300">
                  <strong>Resolution:</strong> {d.resolution_summary}
                </p>

                <div className="flex flex-wrap items-center gap-3 text-[11px]">
                  {d.primary_evidence_urls.map((url, idx) => (
                    <a
                      key={url}
                      href={url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]"
                    >
                      Evidence [{idx + 1}]
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  ))}
                  {d.commit_sha && (
                    <a
                      href={`${REPO_URL}/commit/${d.commit_sha}`}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-mono text-[#5A6F7B] hover:text-[#08131A] hover:underline dark:text-slate-400 dark:hover:text-white"
                    >
                      <GitCommitHorizontal className="h-3.5 w-3.5" />
                      {d.commit_sha.slice(0, 8)}
                    </a>
                  )}
                </div>
              </article>
            );
          })}
          {filtered.length === 0 && (
            <div className="rounded-2xl border border-dashed border-[#DCE5E6] p-8 text-center text-xs text-[#5A6F7B] dark:border-white/15 dark:text-slate-400">
              No disputes match the active search or verdict filter.
            </div>
          )}
        </section>
      )}
    </div>
  );
}
