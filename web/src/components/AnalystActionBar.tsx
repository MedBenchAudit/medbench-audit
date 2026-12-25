import { useState } from 'react';
import {
  BookOpen,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Database,
  Download,
  Quote,
} from 'lucide-react';
import type { PublicationDqSummary, PublicationModelRow } from '../lib/types';
import PublicationExportModal from './PublicationExportModal';

export interface AnalystCsvColumn {
  key: string;
  label: string;
}

interface AnalystActionBarProps {
  filename: string;
  columns: AnalystCsvColumn[];
  rows: Array<Record<string, unknown>>;
  rowLabel: string;
  dataAsOf: string;
  treeSha256: string;
  compact?: boolean;
  publicationModels?: PublicationModelRow[];
  activeBenchmarkSlugs?: string[];
  filterSummary?: string;
  dqSummary?: PublicationDqSummary;
}

const V3_DUCKDB_SNIPPET = [
  "-- Load all 5 star-schema tables directly from MedBench Audit v3",
  "SELECT s.model_id, m.open_weight, ROUND(AVG(s.raw_score), 2) AS clean_mean, COUNT(*) AS n_clean",
  "FROM read_parquet('https://medbenchaudit.org/api/v3/warehouse/fact_scores.parquet') s",
  "JOIN read_parquet('https://medbenchaudit.org/api/v3/warehouse/dim_models.parquet') m USING (model_id)",
  "JOIN read_parquet('https://medbenchaudit.org/api/v3/warehouse/dim_benchmarks.parquet') b USING (benchmark_slug)",
  "WHERE b.clean_pool = TRUE GROUP BY 1, 2 ORDER BY clean_mean DESC LIMIT 20;",
].join('\n');

const V3_PYTHON_SNIPPET = [
  'import pandas as pd',
  "scores = pd.read_parquet('https://medbenchaudit.org/api/v3/warehouse/fact_scores.parquet')",
  "models = pd.read_parquet('https://medbenchaudit.org/api/v3/warehouse/dim_models.parquet')",
  'print(scores.shape, models.shape)',
].join('\n');

const V2_DUCKDB_SNIPPET =
  "SELECT * FROM read_parquet('https://medbenchaudit.org/api/v2/exports/medbench-audit-v2-analytical.parquet') LIMIT 20;";
const V2_PYTHON_SNIPPET =
  "import pandas as pd\ndf = pd.read_parquet('https://medbenchaudit.org/api/v2/exports/medbench-audit-v2-analytical.parquet')\nprint(df.shape, df.columns.tolist())";

function escapeCsvCell(value: unknown): string {
  if (value === null || value === undefined) return '';
  const text = String(value);
  if (/[",\n\r]/.test(text)) {
    return `"${text.replace(/"/g, '""')}"`;
  }
  return text;
}

function buildCsvPayload(
  columns: AnalystCsvColumn[],
  rows: Array<Record<string, unknown>>,
): string {
  const header = columns.map((c) => escapeCsvCell(c.label)).join(',');
  const lines = rows.map((row) =>
    columns.map((c) => escapeCsvCell(row[c.key])).join(','),
  );
  return `${[header, ...lines].join('\n')}\n`;
}

export default function AnalystActionBar({
  filename,
  columns,
  rows,
  rowLabel,
  dataAsOf,
  treeSha256,
  compact = false,
  publicationModels,
  activeBenchmarkSlugs = [],
  filterSummary,
  dqSummary,
}: AnalystActionBarProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [pubModalOpen, setPubModalOpen] = useState(false);
  const [notebookApiTab, setNotebookApiTab] = useState<'v3' | 'v2'>('v3');
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const engineVer = dqSummary?.liveBuildVersion ?? dqSummary?.engineVersion ?? '3.0.0';
  const archiveVer = dqSummary?.latestZenodoArchive?.version ?? '4.0.0';
  const archiveDoi = dqSummary?.latestZenodoArchive?.version_doi ?? '10.5281/zenodo.25485733';
  const citation = `MedBench Audit v${engineVer} (Zenodo Archive v${archiveVer}: DOI ${archiveDoi} · Concept DOI: 10.5281/zenodo.25037360) · Snapshot ${dataAsOf} · Tree SHA-256: ${treeSha256.slice(0, 12)} · https://medbenchaudit.org`;

  const canOpenPubKit = Boolean(publicationModels && dqSummary);

  const handleCopy = async (id: string, text: string) => {
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        setCopiedId(id);
        window.setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 2000);
      }
    } catch {
      // Clipboard write unavailable in restricted context
    }
  };

  const handleDownloadCsv = () => {
    const csvText = buildCsvPayload(columns, rows);
    const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const duckdbSnippet = notebookApiTab === 'v3' ? V3_DUCKDB_SNIPPET : V2_DUCKDB_SNIPPET;
  const pythonSnippet = notebookApiTab === 'v3' ? V3_PYTHON_SNIPPET : V2_PYTHON_SNIPPET;

  return (
    <div className="space-y-2">
      <div
        className={`flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#DCE5E6] bg-white/85 px-3.5 py-2.5 dark:border-white/10 dark:bg-[#0C1620]/90 ${
          compact ? 'text-xs' : 'text-xs'
        }`}
      >
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            data-testid="download-filtered-csv"
            onClick={handleDownloadCsv}
            disabled={rows.length === 0}
            className="tactile inline-flex items-center gap-1.5 rounded-xl bg-[#0A8A7E] px-3 py-1.5 font-semibold text-white hover:bg-[#076E64] disabled:cursor-not-allowed disabled:opacity-45 dark:bg-[#2EE6C5] dark:text-[#041214] dark:hover:bg-[#1FD0B0]"
          >
            <Download className="h-3.5 w-3.5" />
            Download Filtered CSV ({rows.length} {rowLabel})
          </button>

          {canOpenPubKit && (
            <button
              type="button"
              data-testid="open-publication-kit"
              onClick={() => setPubModalOpen(true)}
              className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#99F6E4] bg-[#E6F7F5] px-3 py-1.5 font-semibold text-[#076E64] hover:border-[#0A8A7E] dark:border-[#2EE6C5]/40 dark:bg-teal-950/60 dark:text-[#2EE6C5] dark:hover:border-[#2EE6C5]"
            >
              <BookOpen className="h-3.5 w-3.5" />
              Cite &amp; Export for Papers
            </button>
          )}

          <button
            type="button"
            data-testid="copy-snapshot-citation"
            onClick={() => void handleCopy('citation', citation)}
            className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#DCE5E6] bg-[#F5F8F8] px-3 py-1.5 font-medium text-[#08131A] hover:border-[#0A8A7E]/40 dark:border-white/15 dark:bg-[#070F16] dark:text-slate-200 dark:hover:border-[#2EE6C5]/40"
          >
            {copiedId === 'citation' ? (
              <>
                <Check className="h-3.5 w-3.5 text-[#059669] dark:text-emerald-400" />
                Snapshot Citation Copied
              </>
            ) : (
              <>
                <Quote className="h-3.5 w-3.5 text-[#0A8A7E] dark:text-[#2EE6C5]" />
                Copy Snapshot Citation
              </>
            )}
          </button>

          <button
            type="button"
            data-testid="toggle-notebook-drawer"
            aria-expanded={drawerOpen}
            onClick={() => setDrawerOpen((prev) => !prev)}
            className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#DCE5E6] bg-white px-3 py-1.5 font-medium text-[#3D515C] hover:border-[#0A8A7E]/40 hover:text-[#08131A] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300 dark:hover:border-[#2EE6C5]/40 dark:hover:text-white"
          >
            <Database className="h-3.5 w-3.5 text-[#0A8A7E] dark:text-[#2EE6C5]" />
            DuckDB / Python Notebook
            {drawerOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>
        </div>

        <div className="tnum flex flex-wrap items-center gap-2.5 text-[11px] text-[#5A6F7B] dark:text-slate-400">
          <a
            href="https://doi.org/10.5281/zenodo.25037360"
            target="_blank"
            rel="noopener noreferrer"
            className="font-mono font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
          >
            DOI: 10.5281/zenodo.25037360
          </a>
          <span>·</span>
          <span>
            Tree SHA-256: <code className="font-mono">{treeSha256.slice(0, 12)}</code>
          </span>
        </div>
      </div>

      {drawerOpen && (
        <div
          data-testid="notebook-drawer"
          className="grid gap-3 rounded-2xl border border-[#DCE5E6] bg-[#F5F8F8] p-4 dark:border-white/10 dark:bg-[#070F16] lg:grid-cols-2"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 lg:col-span-2">
            <div className="surface-inset inline-flex items-center rounded-xl p-0.5 text-[11px]">
              <button
                type="button"
                onClick={() => setNotebookApiTab('v3')}
                className={`rounded-lg px-2.5 py-1 font-semibold ${
                  notebookApiTab === 'v3'
                    ? 'bg-white text-[#076E64] shadow-xs dark:bg-[#132230] dark:text-[#2EE6C5]'
                    : 'text-[#3D515C] dark:text-slate-400'
                }`}
              >
                v3 Star-Schema Warehouse
              </button>
              <button
                type="button"
                onClick={() => setNotebookApiTab('v2')}
                className={`rounded-lg px-2.5 py-1 font-semibold ${
                  notebookApiTab === 'v2'
                    ? 'bg-white text-[#076E64] shadow-xs dark:bg-[#132230] dark:text-[#2EE6C5]'
                    : 'text-[#3D515C] dark:text-slate-400'
                }`}
              >
                v2 Flat Analytical Export
              </button>
            </div>

            <a
              href="/api/v3/manifests/duckdb_init.sql"
              className="text-[11px] font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              Download full duckdb_init.sql ↓
            </a>
          </div>

          <div className="min-w-0 max-w-full space-y-1.5 rounded-xl border border-[#DCE5E6] bg-white p-3 dark:border-white/10 dark:bg-[#0C1620]">
            <div className="flex items-center justify-between gap-2">
              <span className="min-w-0 truncate text-[11px] font-bold tracking-wide text-[#076E64] uppercase dark:text-[#2EE6C5]">
                DuckDB SQL (Direct Remote Parquet)
              </span>
              <button
                type="button"
                onClick={() => void handleCopy('duckdb', duckdbSnippet)}
                className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[#DCE5E6] px-2 py-0.5 text-[11px] font-medium text-[#3D515C] hover:text-[#08131A] dark:border-white/15 dark:text-slate-300"
              >
                {copiedId === 'duckdb' ? <Check className="h-3 w-3 text-emerald-500" /> : <Copy className="h-3 w-3" />}
                {copiedId === 'duckdb' ? 'Copied' : 'Copy'}
              </button>
            </div>
            <pre className="w-full max-w-full overflow-x-auto font-mono text-[11px] leading-relaxed text-[#08131A] dark:text-slate-200">
              <code>{duckdbSnippet}</code>
            </pre>
          </div>

          <div className="min-w-0 max-w-full space-y-1.5 rounded-xl border border-[#DCE5E6] bg-white p-3 dark:border-white/10 dark:bg-[#0C1620]">
            <div className="flex items-center justify-between gap-2">
              <span className="min-w-0 truncate text-[11px] font-bold tracking-wide text-[#076E64] uppercase dark:text-[#2EE6C5]">
                Python / pandas
              </span>
              <button
                type="button"
                onClick={() => void handleCopy('pandas', pythonSnippet)}
                className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[#DCE5E6] px-2 py-0.5 text-[11px] font-medium text-[#3D515C] hover:text-[#08131A] dark:border-white/15 dark:text-slate-300"
              >
                {copiedId === 'pandas' ? <Check className="h-3 w-3 text-emerald-500" /> : <Copy className="h-3 w-3" />}
                {copiedId === 'pandas' ? 'Copied' : 'Copy'}
              </button>
            </div>
            <pre className="w-full max-w-full overflow-x-auto font-mono text-[11px] leading-relaxed text-[#08131A] dark:text-slate-200">
              <code>{pythonSnippet}</code>
            </pre>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-[11px] text-[#3D515C] lg:col-span-2 dark:text-slate-300">
            <span className="font-semibold">Direct Artifacts:</span>
            <a
              href="/api/v3/warehouse/fact_scores.parquet"
              className="font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              v3 fact_scores.parquet ↓
            </a>
            <a
              href="/api/v3/manifests/duckdb_init.sql"
              className="font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              duckdb_init.sql ↓
            </a>
            <a
              href="/api/v2/exports/medbench-audit-v2-analytical.parquet"
              className="font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              v2 analytical.parquet ↓
            </a>
            <a
              href="/api/v2/exports/medbench-audit-v2-matrix.parquet"
              className="font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              v2 matrix.parquet ↓
            </a>
            <a
              href="/api/v2/data-dictionary.json"
              className="font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              v2 data-dictionary.json ↗
            </a>
          </div>
        </div>
      )}

      {canOpenPubKit && publicationModels && dqSummary && (
        <PublicationExportModal
          open={pubModalOpen}
          onClose={() => setPubModalOpen(false)}
          publicationModels={publicationModels}
          activeBenchmarkSlugs={activeBenchmarkSlugs}
          filterSummary={filterSummary}
          dataAsOf={dataAsOf}
          treeSha256={treeSha256}
          dqSummary={dqSummary}
        />
      )}
    </div>
  );
}
