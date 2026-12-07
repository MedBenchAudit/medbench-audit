import { DISAMBIGUATION, REPO_URL } from '../lib/config';
import BrandLogo from './BrandLogo';

interface FooterProps {
  dataAsOf: string;
  dataStatus: 'draft' | 'verified';
  unverifiedCount: number;
}

export default function Footer({ dataAsOf, dataStatus, unverifiedCount }: FooterProps) {
  return (
    <footer className="mt-16 border-t border-[#DCE5E6] bg-[#F5F8F8]/90 backdrop-blur-md dark:border-white/10 dark:bg-[#060C12]/90">
      <div className="mx-auto max-w-7xl px-4 py-8 text-xs text-[#3D515C] dark:text-slate-400">
        <div className="surface-inset rounded-xl p-4 text-[#08131A] dark:text-white">
          <p className="font-semibold">Independence &amp; Brand Disambiguation</p>
          <p className="mt-1 leading-relaxed text-[#3D515C] dark:text-slate-400">{DISAMBIGUATION}</p>
        </div>

        <div className="mt-6 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div className="space-y-2">
            <a href="/" className="inline-flex no-underline">
              <BrandLogo compact />
            </a>
            <p className="font-medium text-[#08131A] dark:text-slate-200">
              Code: MIT License · Registry &amp; Data: CC-BY-4.0
            </p>
            <p className="tnum">
              Data status: <span className="font-semibold uppercase">{dataStatus}</span> ({unverifiedCount} pending fields) · As of {dataAsOf}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <a href="/observatory/" className="text-[#076E64] hover:underline dark:text-[#2EE6C5]">
              Observatory
            </a>
            <a href="/exports/benchmarks.csv" className="text-[#076E64] hover:underline dark:text-[#2EE6C5]">
              Benchmarks CSV
            </a>
            <a href="/exports/true_index.csv" className="text-[#076E64] hover:underline dark:text-[#2EE6C5]">
              True Index CSV
            </a>
            <a href="/exports/medbench_audit.bib" className="text-[#076E64] hover:underline dark:text-[#2EE6C5]">
              BibTeX
            </a>
            <a href="/api/" className="text-[#076E64] hover:underline dark:text-[#2EE6C5]">
              API Explorer
            </a>
            <a href="/api/v1/index.json" className="text-[#076E64] hover:underline dark:text-[#2EE6C5]">
              Raw JSON
            </a>
            <a
              href={REPO_URL}
              target="_blank"
              rel="noreferrer"
              className="text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              Source Repository
            </a>
          </div>
        </div>
      </div>
    </footer>
  );
}
