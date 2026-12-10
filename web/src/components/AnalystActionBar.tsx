import { useState } from 'react';
import { Check, ChevronDown, ChevronUp, Copy, Database, Download, Quote } from 'lucide-react';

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
}

const DUCKDB_SNIPPET =
  "SELECT * FROM read_parquet('https://medbenchaudit.org/api/v2/exports/medbench-audit-v2-analytical.parquet') LIMIT 20;";
const PYTHON_SNIPPET =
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
}: AnalystActionBarProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const citation = `MedBench Audit v2.0.1 · DOI: 10.5281/zenodo.25037361 · Snapshot ${dataAsOf} · Tree SHA-256: ${treeSha256.slice(0, 12)} · https://medbenchaudit.org`;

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

        <div className="tnum text-[11px] text-[#5A6F7B] dark:text-slate-400">
          Tree SHA-256: <code className="font-mono">{treeSha256.slice(0, 12)}</code>
        </div>
      </div>

      {drawerOpen && (
        <div
          data-testid="notebook-drawer"
          className="grid gap-3 rounded-2xl border border-[#DCE5E6] bg-[#F5F8F8] p-4 dark:border-white/10 dark:bg-[#070F16] lg:grid-cols-2"
        >
          <div className="space-y-1.5 rounded-xl border border-[#DCE5E6] bg-white p-3 dark:border-white/10 dark:bg-[#0C1620]">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-bold tracking-wide text-[#076E64] uppercase dark:text-[#2EE6C5]">
                DuckDB SQL (Direct Remote Parquet)
              </span>
              <button
                type="button"
                onClick={() => void handleCopy('duckdb', DUCKDB_SNIPPET)}
                className="inline-flex items-center gap-1 rounded-md border border-[#DCE5E6] px-2 py-0.5 text-[11px] font-medium text-[#3D515C] hover:text-[#08131A] dark:border-white/15 dark:text-slate-300"
              >
                {copiedId === 'duckdb' ? <Check className="h-3 w-3 text-emerald-500" /> : <Copy className="h-3 w-3" />}
                {copiedId === 'duckdb' ? 'Copied' : 'Copy'}
              </button>
            </div>
            <pre className="overflow-x-auto font-mono text-[11px] leading-relaxed text-[#08131A] dark:text-slate-200">
              <code>{DUCKDB_SNIPPET}</code>
            </pre>
          </div>

          <div className="space-y-1.5 rounded-xl border border-[#DCE5E6] bg-white p-3 dark:border-white/10 dark:bg-[#0C1620]">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-bold tracking-wide text-[#076E64] uppercase dark:text-[#2EE6C5]">
                Python / pandas
              </span>
              <button
                type="button"
                onClick={() => void handleCopy('pandas', PYTHON_SNIPPET)}
                className="inline-flex items-center gap-1 rounded-md border border-[#DCE5E6] px-2 py-0.5 text-[11px] font-medium text-[#3D515C] hover:text-[#08131A] dark:border-white/15 dark:text-slate-300"
              >
                {copiedId === 'pandas' ? <Check className="h-3 w-3 text-emerald-500" /> : <Copy className="h-3 w-3" />}
                {copiedId === 'pandas' ? 'Copied' : 'Copy'}
              </button>
            </div>
            <pre className="overflow-x-auto font-mono text-[11px] leading-relaxed text-[#08131A] dark:text-slate-200">
              <code>{PYTHON_SNIPPET}</code>
            </pre>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-[11px] text-[#3D515C] lg:col-span-2 dark:text-slate-300">
            <span className="font-semibold">Direct Artifacts:</span>
            <a
              href="/api/v2/exports/medbench-audit-v2-analytical.parquet"
              className="font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              analytical.parquet ↓
            </a>
            <a
              href="/api/v2/exports/medbench-audit-v2-matrix.parquet"
              className="font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              matrix.parquet ↓
            </a>
            <a
              href="/api/v2/exports/medbench-audit-v2-matrix.csv"
              className="font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              matrix.csv ↓
            </a>
            <a
              href="/api/v2/data-dictionary.json"
              className="font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              data-dictionary.json ↗
            </a>
          </div>
        </div>
      )}
    </div>
  );
}
