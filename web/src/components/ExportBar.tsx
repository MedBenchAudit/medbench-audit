import { useState } from 'react';
import { Check, Copy, Download, ExternalLink, Flag } from 'lucide-react';
import { NEUTRAL_HARNESS_LINKS, REPO_URL, SITE_URL } from '../lib/config';
import type { ReproduceLink } from '../lib/types';

interface ExportBarProps {
  slug: string;
  name: string;
  bibtex: string;
  harnesses: string[];
  reproduce: ReproduceLink[];
}

function copyText(text: string): Promise<void> {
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

export default function ExportBar({
  slug,
  name,
  bibtex,
  harnesses,
  reproduce,
}: ExportBarProps) {
  const [copiedKey, setCopiedKey] = useState<'bib' | 'badge' | null>(null);

  const badgeMarkdown = `[![MedBench Audit](${SITE_URL}/badges/${slug}.svg)](${SITE_URL}/benchmarks/${slug}/)`;

  const handleCopy = (key: 'bib' | 'badge', text: string) => {
    copyText(text).then(() => {
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey(null), 2000);
    });
  };

  const reproduceList: ReproduceLink[] = [];
  const seenUrls = new Set<string>();
  for (const h of harnesses) {
    const entry = NEUTRAL_HARNESS_LINKS[h];
    if (entry && !seenUrls.has(entry.url)) {
      seenUrls.add(entry.url);
      reproduceList.push(entry);
    }
  }
  for (const r of reproduce) {
    if (r.url !== 'TODO_VERIFY' && !seenUrls.has(r.url)) {
      seenUrls.add(r.url);
      reproduceList.push(r);
    }
  }

  const disputeUrl = `${REPO_URL}/issues/new?template=dispute_audit.yml&title=${encodeURIComponent(
    `[Dispute] ${name} (${slug})`,
  )}`;

  return (
    <div className="no-print glass-card space-y-4 rounded-2xl p-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <img
            src={`/badges/${slug}.svg`}
            alt={`MedBench Audit integrity badge for ${name}`}
            data-testid="badge-img"
            className="h-5"
          />
          <span className="text-xs text-[#475569] dark:text-slate-400">
            Embeddable SVG Integrity Badge
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => handleCopy('bib', bibtex)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-xs font-semibold text-[#0F172A] transition-colors hover:border-[#0D9488] dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-100 dark:hover:border-teal-400"
          >
            {copiedKey === 'bib' ? (
              <Check className="h-3.5 w-3.5 text-[#059669] dark:text-emerald-400" />
            ) : (
              <Copy className="h-3.5 w-3.5 text-[#475569] dark:text-slate-400" />
            )}
            {copiedKey === 'bib' ? 'Copied BibTeX' : 'Copy BibTeX'}
          </button>

          <button
            type="button"
            onClick={() => handleCopy('badge', badgeMarkdown)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-xs font-semibold text-[#0F172A] transition-colors hover:border-[#0D9488] dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-100 dark:hover:border-teal-400"
          >
            {copiedKey === 'badge' ? (
              <Check className="h-3.5 w-3.5 text-[#059669] dark:text-emerald-400" />
            ) : (
              <Copy className="h-3.5 w-3.5 text-[#475569] dark:text-slate-400" />
            )}
            {copiedKey === 'badge' ? 'Copied Badge MD' : 'Copy Badge Markdown'}
          </button>

          <a
            href={`/api/#bench-${slug}`}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-xs font-semibold text-[#0F172A] transition-colors hover:border-[#0D9488] dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-100 dark:hover:border-teal-400"
          >
            <ExternalLink className="h-3.5 w-3.5 text-[#475569] dark:text-slate-400" />
            API Explorer
          </a>

          <a
            href={`/api/v1/benchmarks/${slug}.json`}
            download={`${slug}.json`}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-xs font-semibold text-[#0F172A] transition-colors hover:border-[#0D9488] dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-100 dark:hover:border-teal-400"
          >
            <Download className="h-3.5 w-3.5 text-[#475569] dark:text-slate-400" />
            JSON Audit Card
          </a>

          <a
            href={disputeUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3 py-1.5 text-xs font-semibold text-[#DC2626] transition-colors hover:bg-[#FEE2E2] dark:border-rose-500/35 dark:bg-rose-950/60 dark:text-rose-300 dark:hover:bg-rose-950"
          >
            <Flag className="h-3.5 w-3.5" />
            Dispute This Audit
          </a>
        </div>
      </div>

      {reproduceList.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 border-t border-[#F1F5F9] pt-3 text-xs dark:border-slate-800">
          <span className="font-semibold text-[#475569] dark:text-slate-400">
            Reproduce via neutral harness / official source:
          </span>
          {reproduceList.map((link) => (
            <a
              key={link.url}
              href={link.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1 font-medium text-[#0F766E] transition-colors hover:border-[#0D9488] dark:border-slate-700 dark:bg-slate-800/80 dark:text-teal-300 dark:hover:border-teal-400"
            >
              {link.label}
              <ExternalLink className="h-3 w-3" />
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
