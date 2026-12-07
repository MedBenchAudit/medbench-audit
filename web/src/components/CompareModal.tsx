import { useEffect, useRef, useState } from 'react';
import {
  Check,
  Copy,
  Download,
  ExternalLink,
  Maximize2,
  Minimize2,
  Share2,
  X,
} from 'lucide-react';
import { AXIS_META, SITE_URL, TIER_STYLES } from '../lib/config';
import type { BenchmarkEntry, RiskLevel } from '../lib/types';
import AxisRadarChart from './AxisRadarChart';

interface CompareModalProps {
  benchmarks: BenchmarkEntry[];
  onClose: () => void;
}

const RISK_DOT: Record<RiskLevel, string> = {
  low: 'bg-emerald-500',
  moderate: 'bg-amber-500',
  high: 'bg-rose-500',
};

const VETO_LABEL: Record<string, string> = {
  PUBLIC_LEAK_CAP: 'PUBLIC LEAK CAP',
  GRADING_VALIDITY_CAP: 'GRADING CAP',
  SATURATED_CEILING: 'SATURATED',
  HIGH_HARNESS_VARIANCE: 'HIGH VARIANCE',
};

function copyToClipboard(text: string): Promise<void> {
  if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
    return navigator.clipboard.writeText(text);
  }
  return new Promise((resolve) => {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
    resolve();
  });
}

export default function CompareModal({ benchmarks, onClose }: CompareModalProps) {
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [copiedAction, setCopiedAction] = useState<'url' | 'badge' | 'bibtex' | null>(null);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    closeBtnRef.current?.focus();
    const onKeyDown = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      if (timerRef.current) window.clearTimeout(timerRef.current);
    };
  }, [onClose]);

  const triggerCopy = (kind: 'url' | 'badge' | 'bibtex', text: string, label: string) => {
    copyToClipboard(text).then(() => {
      setCopiedAction(kind);
      setToastMessage(label);
      if (timerRef.current) window.clearTimeout(timerRef.current);
      timerRef.current = window.setTimeout(() => {
        setCopiedAction(null);
        setToastMessage(null);
      }, 2200);
    });
  };

  const handleShareUrl = () => {
    const slugs = benchmarks.map((b) => b.slug).join(',');
    const origin = typeof window !== 'undefined' ? window.location.origin : SITE_URL;
    const shareUrl = `${origin}/observatory/?compare=${encodeURIComponent(slugs)}`;
    triggerCopy('url', shareUrl, 'Copied comparison URL');
  };

  const handleCopyBadges = () => {
    const md = benchmarks
      .map(
        (b) =>
          `[![MedBench Audit ${b.name}](${SITE_URL}/badges/${b.slug}.svg)](${SITE_URL}/benchmarks/${b.slug}/)`,
      )
      .join('\n');
    triggerCopy(
      'badge',
      md,
      `Copied ${benchmarks.length} SVG badge markdown${benchmarks.length > 1 ? 's' : ''}`,
    );
  };

  const handleExportBibtex = () => {
    const bib = benchmarks.map((b) => b.bibtex).join('\n\n');
    triggerCopy(
      'bibtex',
      bib,
      `Copied ${benchmarks.length} BibTeX entr${benchmarks.length > 1 ? 'ies' : 'y'}`,
    );
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center overscroll-contain bg-[#08131A]/50 p-3 backdrop-blur-md sm:p-5 dark:bg-black/75"
      onClick={(ev) => {
        if (ev.target === ev.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="compare-modal-title"
        className={`relative flex max-h-[90vh] w-full flex-col overflow-hidden rounded-2xl border border-[#DCE5E6] bg-white/95 shadow-2xl backdrop-blur-xl transition-[max-width] duration-200 dark:border-white/15 dark:bg-[#0C1620]/95 ${
          expanded ? 'max-w-7xl' : 'max-w-5xl'
        }`}
      >
        {/* Header */}
        <div className="flex items-center justify-between gap-3 border-b border-[#DCE5E6] bg-white/90 px-5 py-3.5 backdrop-blur-md dark:border-white/10 dark:bg-[#0C1620]/90">
          <div>
            <h2
              id="compare-modal-title"
              className="text-base font-bold tracking-tight text-[#0F172A] sm:text-lg dark:text-white"
            >
              Side-by-Side Benchmark Comparison
            </h2>
            <p className="text-xs text-[#64748B] dark:text-slate-400">
              {benchmarks.length} benchmarks · 6-axis radar overlay &amp; methodological diff
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setExpanded((prev) => !prev)}
              className="hidden items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 text-xs font-medium text-[#334155] transition-colors hover:border-[#CBD5E1] hover:text-[#0F172A] sm:inline-flex dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-300 dark:hover:text-white"
            >
              {expanded ? (
                <>
                  <Minimize2 className="h-3.5 w-3.5" />
                  Standard
                </>
              ) : (
                <>
                  <Maximize2 className="h-3.5 w-3.5" />
                  Expand
                </>
              )}
            </button>
            <button
              ref={closeBtnRef}
              type="button"
              onClick={onClose}
              className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 text-xs font-medium text-[#334155] transition-colors hover:border-[#CBD5E1] hover:text-[#0F172A] dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-300 dark:hover:text-white"
              aria-label="Close comparison dialog"
            >
              <X className="h-4 w-4" />
              <span className="hidden sm:inline">Close</span>
            </button>
          </div>
        </div>

        {/* Scrollable Content */}
        <div className="flex-1 space-y-6 overflow-y-auto p-5">
          {/* Top 2-Column Stage: Layered Radar + Scorecard Summary */}
          <div className="grid gap-5 lg:grid-cols-12">
            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC]/80 p-4 lg:col-span-6 dark:border-slate-800 dark:bg-slate-900/60">
              <AxisRadarChart benchmarks={benchmarks} height={300} />
            </div>

            <div className="overflow-hidden rounded-xl border border-[#E2E8F0] bg-white lg:col-span-6 dark:border-slate-800 dark:bg-slate-900/50">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[11px] font-semibold text-[#64748B] dark:border-slate-800 dark:bg-slate-900/80 dark:text-slate-400">
                    <th className="px-4 py-2.5">Benchmark</th>
                    <th className="px-3 py-2.5 text-right">Score</th>
                    <th className="px-3 py-2.5 text-center">Grade</th>
                    <th className="px-3 py-2.5 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]/80 dark:divide-slate-800">
                  {benchmarks.map((b) => {
                    const st = TIER_STYLES[b.computed.tier];
                    const isHealthy = b.computed.health_status === 'ACTIVE' && b.computed.veto_flags.length === 0;
                    return (
                      <tr key={b.slug} className="align-middle">
                        <td className="px-4 py-3">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <a
                              href={`/benchmarks/${b.slug}/`}
                              className="inline-flex items-center gap-1 font-bold text-[#0F172A] hover:text-[#0D9488] dark:text-white dark:hover:text-teal-300"
                            >
                              {b.name}
                              <ExternalLink className="h-3 w-3 opacity-60" />
                            </a>
                            {b.computed.veto_flags.map((flag) => (
                              <span
                                key={flag}
                                className="rounded-full bg-[#FEF2F2] px-2 py-0.5 text-[10px] font-bold text-[#DC2626] dark:bg-rose-950/70 dark:text-rose-300"
                              >
                                {VETO_LABEL[flag] ?? flag}
                              </span>
                            ))}
                          </div>
                          <div className="mt-0.5 text-[11px] text-[#64748B] dark:text-slate-400">
                            {b.access} · {b.modality} · {b.release_year}
                          </div>
                        </td>
                        <td className="tnum px-3 py-3 text-right text-sm font-bold text-[#0F172A] dark:text-white">
                          {b.computed.effective_score.toFixed(1)}
                        </td>
                        <td className="px-3 py-3 text-center">
                          <span
                            className={`tnum inline-flex h-6 min-w-[26px] items-center justify-center rounded-md border px-1.5 text-xs font-bold ${st.bg} ${st.fg} ${st.border}`}
                          >
                            {b.computed.tier}
                          </span>
                        </td>
                        <td className="px-3 py-3 text-right">
                          <span
                            className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              isHealthy
                                ? 'bg-emerald-500/15 text-[#059669] dark:text-emerald-300'
                                : 'bg-rose-500/15 text-[#DC2626] dark:text-rose-300'
                            }`}
                          >
                            {b.computed.health_status}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Detailed 6-Axis Diff Table */}
          <div className="overflow-x-auto rounded-xl border border-[#E2E8F0] dark:border-slate-800">
            <table className="w-full min-w-[700px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[#E2E8F0] bg-[#F8FAFC] dark:border-slate-800 dark:bg-slate-900/80">
                  <th className="p-3 font-semibold text-[#475569] dark:text-slate-300">
                    Integrity axis
                  </th>
                  {benchmarks.map((b) => (
                    <th key={b.slug} className="p-3 font-bold text-[#0F172A] dark:text-white">
                      {b.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] dark:divide-slate-800">
                {AXIS_META.map((ax) => {
                  const maxScore = Math.max(...benchmarks.map((b) => b.axes[ax.key].score));
                  return (
                    <tr key={ax.key} className="align-top">
                      <td className="p-3 font-semibold text-[#0F172A] dark:text-slate-100">
                        {ax.label}
                        <span className="tnum block text-[11px] font-normal text-[#64748B] dark:text-slate-400">
                          Weight {(ax.weight * 100).toFixed(0)}%
                        </span>
                      </td>
                      {benchmarks.map((b) => {
                        const entry = b.axes[ax.key];
                        const isBest = benchmarks.length > 1 && entry.score === maxScore;
                        return (
                          <td key={b.slug} className="p-3">
                            <div className="flex items-center gap-1.5">
                              <span
                                className={`inline-block h-2.5 w-2.5 rounded-full ${RISK_DOT[entry.risk_level]}`}
                                title={`Risk: ${entry.risk_level}`}
                              />
                              <span
                                className={`tnum font-bold ${
                                  isBest
                                    ? 'text-[#0F766E] dark:text-teal-300'
                                    : 'text-[#0F172A] dark:text-white'
                                }`}
                              >
                                {entry.score.toFixed(1)}/10
                              </span>
                            </div>
                            <p className="mt-1 leading-relaxed text-[#475569] dark:text-slate-400">
                              {entry.rationale}
                            </p>
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Floating Dark Bottom Action Dock */}
        <div className="shrink-0 flex flex-col items-center gap-2 border-t border-[#E2E8F0]/80 bg-white/90 px-4 py-3 backdrop-blur-md dark:border-slate-800 dark:bg-[#111827]/90">
          {toastMessage && (
            <div
              role="status"
              aria-live="polite"
              data-testid="compare-toast"
              className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-[#0F172A]/95 px-3 py-1 text-xs font-semibold text-emerald-300 shadow-lg backdrop-blur-md"
            >
              <Check className="h-3.5 w-3.5" />
              {toastMessage}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-center gap-1.5 rounded-full border border-white/15 bg-[#0F172A]/95 px-2.5 py-1.5 text-white shadow-xl backdrop-blur-md dark:bg-[#020617]/95">
            <button
              type="button"
              data-testid="compare-share-url"
              onClick={handleShareUrl}
              className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:bg-white/10 hover:text-white"
            >
              {copiedAction === 'url' ? (
                <Check className="h-3.5 w-3.5 text-emerald-400" />
              ) : (
                <Share2 className="h-3.5 w-3.5 text-teal-300" />
              )}
              {copiedAction === 'url' ? 'Copied' : 'Share URL'}
            </button>

            <span aria-hidden="true" className="h-4 w-px bg-white/15" />

            <button
              type="button"
              data-testid="compare-copy-badge"
              onClick={handleCopyBadges}
              className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:bg-white/10 hover:text-white"
            >
              {copiedAction === 'badge' ? (
                <Check className="h-3.5 w-3.5 text-emerald-400" />
              ) : (
                <Copy className="h-3.5 w-3.5 text-teal-300" />
              )}
              {copiedAction === 'badge' ? 'Copied' : 'Copy SVG Badge'}
            </button>

            <span aria-hidden="true" className="h-4 w-px bg-white/15" />

            <button
              type="button"
              data-testid="compare-export-bibtex"
              onClick={handleExportBibtex}
              className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:bg-white/10 hover:text-white"
            >
              {copiedAction === 'bibtex' ? (
                <Check className="h-3.5 w-3.5 text-emerald-400" />
              ) : (
                <Download className="h-3.5 w-3.5 text-teal-300" />
              )}
              {copiedAction === 'bibtex' ? 'Copied' : 'Export BibTeX'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
