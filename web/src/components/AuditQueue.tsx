import type { BenchmarkEntry } from '../lib/types';

interface AuditQueueProps {
  items: BenchmarkEntry[];
}

export default function AuditQueue({ items }: AuditQueueProps) {
  return (
    <section
      aria-labelledby="audit-queue-heading"
      data-testid="audit-queue"
      className="glass-card mt-10 rounded-2xl p-5 sm:p-6"
    >
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2
            id="audit-queue-heading"
            className="font-display text-lg font-bold tracking-tight text-[#08131A] dark:text-white"
          >
            Audit Queue (Upcoming)
          </h2>
          <p className="text-xs text-[#3D515C] dark:text-slate-400">
            Benchmarks staged in <code className="font-mono text-[11px]">registry/backlog/benchmarks/</code>{' '}
            awaiting full clinical sign-off before entering the strict Golden Core.
          </p>
        </div>
        <span className="tnum inline-flex self-start rounded-full border border-[#DCE5E6] bg-[#EBF1F2] px-3 py-1 text-[11px] font-semibold text-[#3D515C] dark:border-white/15 dark:bg-[#132230] dark:text-slate-300">
          {items.length} queued
        </span>
      </div>

      {items.length === 0 ? (
        <p className="mt-3 text-xs text-[#5A6F7B] dark:text-slate-400">
          No benchmarks currently queued in the backlog. Submit new candidates via{' '}
          <code className="font-mono text-[11px]">python -m engine.cli new-audit &lt;slug&gt; --backlog</code>.
        </p>
      ) : (
        <div className="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {items.map((b) => {
            const hasPaper = b.paper_url !== 'TODO_VERIFY';
            const hasRepo = Boolean(b.repo_url && b.repo_url !== 'TODO_VERIFY');
            const primaryHref = hasPaper ? b.paper_url : hasRepo ? (b.repo_url as string) : null;

            return (
              <div
                key={b.slug}
                className="surface-inset flex min-w-0 flex-col justify-between gap-2.5 rounded-xl p-3.5 text-xs transition-colors hover:border-[#B8C8CA] dark:hover:border-[#2EE6C5]/30"
              >
                <div className="min-w-0 space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    {primaryHref ? (
                      <a
                        href={primaryHref}
                        target="_blank"
                        rel="noreferrer"
                        className="truncate font-bold text-[#08131A] hover:text-[#0A8A7E] hover:underline dark:text-white dark:hover:text-[#2EE6C5]"
                      >
                        {b.name}
                      </a>
                    ) : (
                      <a
                        href="/methodology/#governance"
                        className="truncate font-bold text-[#08131A] hover:text-[#0A8A7E] hover:underline dark:text-white dark:hover:text-[#2EE6C5]"
                      >
                        {b.name}
                      </a>
                    )}
                    <a
                      href="/methodology/#governance"
                      className="shrink-0 rounded-full border border-[#FDE68A] bg-[#FFFBEB] px-2 py-0.5 text-[10px] font-semibold text-[#D97706] no-underline hover:opacity-80 dark:border-amber-500/35 dark:bg-amber-950/60 dark:text-amber-300"
                    >
                      Queued · Backlog
                    </a>
                  </div>

                  <p className="truncate text-[#3D515C] dark:text-slate-400">
                    {b.steward === 'TODO_VERIFY' ? 'Steward pending verification' : b.steward} ·{' '}
                    <span className="tnum">{b.release_year}</span> ·{' '}
                    <a
                      href={`/observatory/?task=${encodeURIComponent(b.clinical_task_tier)}#matrix-heading`}
                      className="hover:text-[#0A8A7E] hover:underline dark:hover:text-[#2EE6C5]"
                    >
                      {b.clinical_task_tier}
                    </a>
                  </p>
                </div>

                <div className="flex items-center justify-between gap-2 border-t border-[#DCE5E6]/80 pt-2 dark:border-white/8">
                  <div className="flex items-center gap-1.5">
                    <a
                      href={`/observatory/?modality=${encodeURIComponent(b.modality)}#matrix-heading`}
                      className="rounded-md bg-white px-2 py-0.5 text-[10px] font-medium text-[#3D515C] no-underline ring-1 ring-[#DCE5E6] hover:text-[#08131A] dark:bg-[#0C1620] dark:text-slate-300 dark:ring-white/10 dark:hover:text-white"
                    >
                      {b.modality}
                    </a>
                    <a
                      href={`/observatory/?access=${encodeURIComponent(b.access)}#matrix-heading`}
                      className="rounded-md bg-white px-2 py-0.5 text-[10px] font-medium text-[#3D515C] no-underline ring-1 ring-[#DCE5E6] hover:text-[#08131A] dark:bg-[#0C1620] dark:text-slate-300 dark:ring-white/10 dark:hover:text-white"
                    >
                      {b.access}
                    </a>
                  </div>

                  <div className="flex shrink-0 items-center gap-2.5">
                    {hasRepo && (
                      <a
                        href={b.repo_url as string}
                        target="_blank"
                        rel="noreferrer"
                        className="font-medium text-[#3D515C] hover:text-[#076E64] hover:underline dark:text-slate-400 dark:hover:text-[#2EE6C5]"
                      >
                        Repo ↗
                      </a>
                    )}
                    {hasPaper ? (
                      <a
                        href={b.paper_url}
                        target="_blank"
                        rel="noreferrer"
                        className="font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
                      >
                        Primary Paper ↗
                      </a>
                    ) : (
                      <a
                        href="/methodology/#governance"
                        className="font-medium text-[#5A6F7B] hover:text-[#076E64] hover:underline dark:text-slate-400 dark:hover:text-[#2EE6C5]"
                      >
                        Audit Criteria →
                      </a>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
