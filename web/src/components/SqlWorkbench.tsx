import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Database,
  Download,
  FileCode2,
  Play,
  RotateCcw,
  Share2,
  Terminal,
} from 'lucide-react';
import {
  STARTER_QUERIES,
  STATIC_TABLE_SCHEMAS,
  WAREHOUSE_TABLES,
  type StarterQuery,
  type WorkbenchPersona,
} from '../lib/workbenchQueries';
import { readParams, writeParams } from '../lib/urlState';

interface SqlWorkbenchProps {
  engineVersion: string;
  dataAsOf: string;
  treeSha256: string;
  dqPassed: boolean;
  tableCounts: Record<string, number>;
}

interface SchemaCol {
  name: string;
  type: string;
}

const PERSONAS: WorkbenchPersona[] = [
  'Clinical & Academic Researchers',
  'Healthcare Data Analysts',
  'Data & ML Engineers',
];

const PREVIEW_CAP = 250;

function downloadBlob(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

function escapeCsvCell(val: unknown): string {
  if (val === null || val === undefined) return '';
  const s = typeof val === 'bigint' ? val.toString() : String(val);
  if (/[",\n\r]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

function formatCell(val: unknown): string {
  if (val === null || val === undefined) return 'null';
  if (typeof val === 'bigint') return val.toString();
  if (typeof val === 'object') return JSON.stringify(val);
  const s = String(val);
  if (/^"\d+(?:\.\d+)?"$/.test(s)) return s.slice(1, -1);
  return s;
}

export default function SqlWorkbench({
  engineVersion,
  dataAsOf,
  treeSha256,
  dqPassed,
  tableCounts,
}: SqlWorkbenchProps) {
  const [sql, setSql] = useState(STARTER_QUERIES[0].sql);
  const [activeQueryId, setActiveQueryId] = useState<string>(STARTER_QUERIES[0].id);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [statusMsg, setStatusMsg] = useState('Loading DuckDB-Wasm from jsDelivr CDN...');
  const [running, setRunning] = useState(false);
  const [queryError, setQueryError] = useState<string | null>(null);
  const [columns, setColumns] = useState<string[]>([]);
  const [rows, setRows] = useState<Array<Record<string, unknown>>>([]);
  const [elapsedMs, setElapsedMs] = useState<number | null>(null);
  const [schemas, setSchemas] = useState<Record<string, SchemaCol[]>>(STATIC_TABLE_SCHEMAS);
  const [openTables, setOpenTables] = useState<Record<string, boolean>>({
    fact_scores: true,
    dim_benchmarks: true,
    dim_models: false,
    fact_claims_vs_replications: false,
    fact_failure_modes: false,
  });
  const [schemaOpen, setSchemaOpen] = useState<boolean>(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 1024 : false,
  );
  const [copiedSql, setCopiedSql] = useState(false);
  const [sharedUrl, setSharedUrl] = useState(false);

  const connRef = useRef<{ query: (q: string) => Promise<{ schema: { fields: Array<{ name: string }> }; toArray: () => Array<{ toJSON: () => Record<string, unknown> }> }> } | null>(null);
  const dbRef = useRef<{ terminate: () => Promise<void> } | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const executeSql = useCallback(async (queryText: string) => {
    const conn = connRef.current;
    if (!conn) return;
    setRunning(true);
    setQueryError(null);
    const t0 = performance.now();
    try {
      const result = await conn.query(queryText);
      const t1 = performance.now();
      const cols = result.schema.fields.map((f) => f.name);
      const outRows = result.toArray().map((r) => r.toJSON());
      setColumns(cols);
      setRows(outRows);
      setElapsedMs(Math.round(t1 - t0));
    } catch (err: unknown) {
      setQueryError(err instanceof Error ? err.message : String(err));
    } finally {
      setRunning(false);
    }
  }, []);

  useEffect(() => {
    const p = readParams();
    const urlSql = p.get('sql');
    const initialSql = urlSql && urlSql.trim() ? urlSql : STARTER_QUERIES[0].sql;
    if (urlSql && urlSql.trim()) {
      setSql(urlSql);
      setActiveQueryId('custom');
    }

    let cancelled = false;
    let workerUrl: string | null = null;

    async function boot() {
      try {
        setStatusMsg('Downloading DuckDB-Wasm engine from jsDelivr...');
        const duckdb = await import('@duckdb/duckdb-wasm');
        const bundles = duckdb.getJsDelivrBundles();
        const bundle = await duckdb.selectBundle(bundles);
        if (!bundle.mainWorker) {
          throw new Error('No compatible DuckDB-Wasm worker bundle found');
        }
        workerUrl = URL.createObjectURL(
          new Blob([`importScripts("${bundle.mainWorker}");`], {
            type: 'text/javascript',
          }),
        );
        const worker = new Worker(workerUrl);
        const logger = new duckdb.ConsoleLogger(duckdb.LogLevel.WARNING);
        const db = new duckdb.AsyncDuckDB(logger, worker);
        await db.instantiate(bundle.mainModule, bundle.pthreadWorker);
        if (cancelled) {
          await db.terminate();
          return;
        }
        dbRef.current = db;
        const conn = await db.connect();
        connRef.current = conn;

        setStatusMsg('Mounting 5 Star-Schema Parquet tables...');
        const origin = window.location.origin;
        const loadedSchemas: Record<string, SchemaCol[]> = {};
        for (const tname of WAREHOUSE_TABLES) {
          const parquetUrl = `${origin}/api/v3/warehouse/${tname}.parquet`;
          await conn.query(
            `CREATE OR REPLACE VIEW ${tname} AS SELECT * FROM read_parquet('${parquetUrl}');`,
          );
          const desc = await conn.query(`DESCRIBE ${tname};`);
          loadedSchemas[tname] = desc.toArray().map((r) => {
            const obj = r.toJSON();
            return {
              name: String(obj.column_name ?? ''),
              type: String(obj.column_type ?? ''),
            };
          });
        }
        if (cancelled) return;
        setSchemas(loadedSchemas);
        setStatus('ready');
        setStatusMsg('DuckDB-Wasm ready');
        await executeSql(initialSql);
      } catch (err: unknown) {
        if (!cancelled) {
          setStatus('error');
          setStatusMsg(err instanceof Error ? err.message : 'Failed to initialize DuckDB-Wasm');
        }
      }
    }

    void boot();
    return () => {
      cancelled = true;
      if (workerUrl) URL.revokeObjectURL(workerUrl);
      if (dbRef.current) {
        void dbRef.current.terminate();
      }
    };
  }, [executeSql]);

  const insertToken = (token: string) => {
    const el = textareaRef.current;
    if (!el) {
      setSql((prev) => `${prev}${prev.endsWith(' ') ? '' : ' '}${token}`);
      return;
    }
    const start = el.selectionStart ?? sql.length;
    const end = el.selectionEnd ?? sql.length;
    const next = sql.slice(0, start) + token + sql.slice(end);
    setSql(next);
    window.requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(start + token.length, start + token.length);
    });
  };

  const selectStarter = (q: StarterQuery) => {
    setSql(q.sql);
    setActiveQueryId(q.id);
    writeParams({ sql: null }, {});
    if (status === 'ready') {
      void executeSql(q.sql);
    }
  };

  const handleShare = () => {
    writeParams({ sql }, {});
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      void navigator.clipboard.writeText(window.location.href);
    }
    setSharedUrl(true);
    window.setTimeout(() => setSharedUrl(false), 2000);
  };

  const handleCopySql = () => {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      void navigator.clipboard.writeText(sql);
    }
    setCopiedSql(true);
    window.setTimeout(() => setCopiedSql(false), 2000);
  };

  const exportCsv = () => {
    const header = columns.map(escapeCsvCell).join(',');
    const lines = rows.map((r) => columns.map((c) => escapeCsvCell(r[c])).join(','));
    downloadBlob('medbench-workbench-export.csv', [header, ...lines].join('\n') + '\n', 'text/csv;charset=utf-8;');
  };

  const exportJson = () => {
    const safe = rows.map((r) => {
      const out: Record<string, unknown> = {};
      for (const c of columns) {
        const v = r[c];
        out[c] = typeof v === 'bigint' ? Number(v) : v;
      }
      return out;
    });
    downloadBlob(
      'medbench-workbench-export.json',
      JSON.stringify(safe, null, 2) + '\n',
      'application/json;charset=utf-8;',
    );
  };

  const visibleRows = useMemo(() => rows.slice(0, PREVIEW_CAP), [rows]);

  return (
    <div className="space-y-6">
      {/* Reproducibility Downloads Bar */}
      <div className="glass-card flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
        <div className="space-y-0.5 text-xs">
          <div className="font-bold text-[#08131A] dark:text-white">
            Hash-Pinned Reproducibility Artifacts (v{engineVersion} · {dataAsOf})
          </div>
          <div className="tnum text-[#5A6F7B] dark:text-slate-400">
            v4.0.0 Version DOI:{' '}
            <a
              href="https://doi.org/10.5281/zenodo.25485733"
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              10.5281/zenodo.25485733
            </a>
            {' '}· Concept DOI:{' '}
            <a
              href="https://doi.org/10.5281/zenodo.25037360"
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              10.5281/zenodo.25037360
            </a>
            {' '}· Previous Archive v3.0.0 (
            <a
              href="https://doi.org/10.5281/zenodo.25448287"
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              10.5281/zenodo.25448287
            </a>
            ) · Tree SHA-256: <code className="font-mono">{treeSha256.slice(0, 12)}</code> · Canonical SQL grain:{' '}
            <code className="font-mono">is_canonical_run = TRUE</code> (see{' '}
            <a href="/api/v3/dq_report.json" className="font-mono underline">
              dq_report.json
            </a>{' '}
            for column fill rates)
          </div>
        </div>
        <div className="flex flex-wrap gap-2 text-xs font-semibold">
          <a
            href="/api/v3/reproducibility/medbench_audit_v3_reproduce.ipynb"
            download="medbench_audit_v3_reproduce.ipynb"
            className="inline-flex items-center gap-1 rounded-lg bg-[#0A8A7E] px-3 py-1.5 text-white no-underline hover:bg-[#076E64] dark:bg-[#2EE6C5] dark:text-[#061319]"
          >
            <Download className="h-3.5 w-3.5" />
            Jupyter (.ipynb)
          </a>
          <a
            href="/api/v3/reproducibility/medbench_audit_v3_reproduce.R"
            download="medbench_audit_v3_reproduce.R"
            className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5E6] bg-white px-3 py-1.5 text-[#08131A] no-underline hover:border-[#0A8A7E] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200"
          >
            <FileCode2 className="h-3.5 w-3.5" />
            R Script (.R)
          </a>
          <a
            href="/api/v3/manifests/duckdb_init.sql"
            className="rounded-lg border border-[#DCE5E6] bg-white px-2.5 py-1.5 text-[#08131A] no-underline dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200"
          >
            duckdb_init.sql
          </a>
          <a
            href="/api/v3/manifests/dbt_sources.yml"
            className="rounded-lg border border-[#DCE5E6] bg-white px-2.5 py-1.5 text-[#08131A] no-underline dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200"
          >
            dbt_sources.yml
          </a>
        </div>
      </div>

      <div className="grid min-w-0 gap-6 lg:grid-cols-12">
        {/* Schema Explorer Sidebar (rendered below SQL editor on mobile, left on desktop) */}
        <aside className="order-2 min-w-0 space-y-4 lg:order-1 lg:col-span-4">
          <div className="glass-card rounded-2xl p-4">
            <button
              type="button"
              aria-expanded={schemaOpen}
              onClick={() => setSchemaOpen((p) => !p)}
              className="flex min-h-[44px] w-full items-center justify-between text-left lg:min-h-0"
            >
              <span className="inline-flex items-center gap-2 text-sm font-bold text-[#08131A] dark:text-white">
                {schemaOpen ? (
                  <ChevronDown className="h-4 w-4 text-[#0A8A7E] dark:text-[#2EE6C5]" />
                ) : (
                  <ChevronRight className="h-4 w-4 text-[#0A8A7E] dark:text-[#2EE6C5]" />
                )}
                <Database className="h-4 w-4 text-[#0A8A7E] dark:text-[#2EE6C5]" />
                Schema Explorer
              </span>
              <span className="rounded-full bg-[#ECFDF5] px-2 py-0.5 text-xs font-bold text-[#059669] sm:text-[11px] dark:bg-emerald-950/60 dark:text-emerald-300">
                {dqPassed ? 'DQ PASSED' : 'CHECK'}
              </span>
            </button>

            {schemaOpen && (
              <div className="mt-3 space-y-2">
                {WAREHOUSE_TABLES.map((tname) => {
                  const isOpen = !!openTables[tname];
                  const cols = schemas[tname] ?? [];
                  const showCols = isOpen && cols.length > 0;
                  return (
                    <div
                      key={tname}
                      className="rounded-xl border border-[#DCE5E6] bg-[#F5F8F8]/70 dark:border-white/10 dark:bg-[#0C1620]/70"
                    >
                      <div className="flex items-center justify-between px-3 py-2 text-xs">
                        <button
                          type="button"
                          aria-expanded={showCols}
                          onClick={() =>
                            setOpenTables((prev) => ({ ...prev, [tname]: !prev[tname] }))
                          }
                          className="inline-flex min-h-[36px] items-center gap-1.5 font-mono font-bold text-[#08131A] dark:text-slate-100"
                        >
                          {showCols ? (
                            <ChevronDown className="h-3.5 w-3.5" />
                          ) : (
                            <ChevronRight className="h-3.5 w-3.5" />
                          )}
                          {tname}
                        </button>
                        <div className="flex items-center gap-1.5">
                          <span className="tnum text-xs text-[#5A6F7B] sm:text-[11px] dark:text-slate-400">
                            {tableCounts[tname] ?? 0} rows
                          </span>
                          <button
                            type="button"
                            onClick={() => insertToken(tname)}
                            title={`Insert ${tname}`}
                            className="min-h-[32px] min-w-[32px] rounded bg-white px-2 py-0.5 text-xs font-semibold text-[#076E64] shadow-2xs sm:min-h-0 sm:min-w-0 sm:px-1.5 sm:text-[11px] dark:bg-[#132230] dark:text-[#2EE6C5]"
                          >
                            +
                          </button>
                        </div>
                      </div>
                      {showCols && (
                        <div className="space-y-0.5 border-t border-[#DCE5E6]/70 px-3 py-2 dark:border-white/10">
                          {cols.map((c) => (
                            <button
                              key={c.name}
                              type="button"
                              onClick={() => insertToken(c.name)}
                              className="flex w-full items-center justify-between rounded px-1.5 py-0.5 text-left text-xs sm:text-[11px] hover:bg-white dark:hover:bg-[#132230]"
                            >
                              <span className="font-mono text-[#08131A] dark:text-slate-200">
                                {c.name}
                              </span>
                              <span className="font-mono text-xs text-[#5A6F7B] sm:text-[11px] dark:text-slate-400">
                                {c.type}
                              </span>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* 9 Starter Queries by Persona */}
          <div className="glass-card space-y-3 rounded-2xl p-4">
            <div className="text-xs font-bold tracking-wide text-[#076E64] uppercase dark:text-[#2EE6C5]">
              {STARTER_QUERIES.length} Verified Starter Queries
            </div>
            {PERSONAS.map((persona) => (
              <div key={persona} className="space-y-1.5">
                <div className="text-[11px] font-bold text-[#5A6F7B] dark:text-slate-400">
                  {persona}
                </div>
                {STARTER_QUERIES.filter((q) => q.persona === persona).map((q) => (
                  <button
                    key={q.id}
                    type="button"
                    onClick={() => selectStarter(q)}
                    className={`w-full rounded-xl border p-2.5 text-left text-xs transition-colors ${
                      activeQueryId === q.id
                        ? 'border-[#0A8A7E] bg-[#E6F7F5]/80 text-[#08131A] dark:border-[#2EE6C5]/50 dark:bg-teal-950/40 dark:text-white'
                        : 'border-[#DCE5E6] bg-white/80 text-[#3D515C] hover:border-[#0A8A7E]/50 dark:border-white/10 dark:bg-[#0C1620] dark:text-slate-300'
                    }`}
                  >
                    <div className="font-semibold">{q.title}</div>
                    <div className="mt-0.5 text-[11px] text-[#5A6F7B] dark:text-slate-400">
                      {q.description}
                    </div>
                  </button>
                ))}
              </div>
            ))}
          </div>
        </aside>

        {/* SQL Editor & Results (above the fold on mobile, right on desktop) */}
        <div id="sql-editor" className="order-1 min-w-0 scroll-mt-24 space-y-4 lg:order-2 lg:col-span-8">
          <div className="glass-card space-y-3 rounded-2xl p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex items-center gap-2 text-xs">
                <Terminal className="h-4 w-4 text-[#0A8A7E] dark:text-[#2EE6C5]" />
                <span
                  className={`font-semibold ${
                    status === 'ready'
                      ? 'text-[#059669] dark:text-emerald-400'
                      : status === 'error'
                        ? 'text-[#DC2626] dark:text-rose-400'
                        : 'text-[#D97706] dark:text-amber-400'
                  }`}
                >
                  {statusMsg}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
                <button
                  type="button"
                  disabled={status !== 'ready' || running}
                  onClick={() => void executeSql(sql)}
                  className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg bg-[#0A8A7E] px-3 py-1.5 text-white hover:bg-[#076E64] disabled:opacity-60 sm:min-h-[34px] dark:bg-[#2EE6C5] dark:text-[#061319]"
                >
                  <Play className="h-3.5 w-3.5" />
                  {status === 'loading'
                    ? statusMsg.includes('Mounting')
                      ? 'Mounting 5 tables…'
                      : 'Loading DuckDB…'
                    : running
                      ? 'Running…'
                      : 'Run Query (Ctrl+Enter)'}
                </button>
                <button
                  type="button"
                  onClick={() => selectStarter(STARTER_QUERIES[0])}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5E6] px-2.5 py-1.5 text-[#3D515C] dark:border-white/15 dark:text-slate-300"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Reset
                </button>
                <button
                  type="button"
                  onClick={handleCopySql}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5E6] px-2.5 py-1.5 text-[#3D515C] dark:border-white/15 dark:text-slate-300"
                >
                  {copiedSql ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  {copiedSql ? 'Copied' : 'Copy SQL'}
                </button>
                <button
                  type="button"
                  onClick={handleShare}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5E6] px-2.5 py-1.5 text-[#3D515C] dark:border-white/15 dark:text-slate-300"
                >
                  <Share2 className="h-3.5 w-3.5" />
                  {sharedUrl ? 'URL Copied' : 'Share'}
                </button>
              </div>
            </div>

            <textarea
              ref={textareaRef}
              aria-label="DuckDB SQL query editor"
              value={sql}
              onChange={(e) => {
                setSql(e.target.value);
                setActiveQueryId('custom');
              }}
              onKeyDown={(e) => {
                if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && status === 'ready') {
                  e.preventDefault();
                  void executeSql(sql);
                }
              }}
              rows={11}
              spellCheck={false}
              className="w-full rounded-xl border border-[#DCE5E6] bg-[#0B1218] p-3.5 font-mono text-xs leading-relaxed text-slate-100 focus:border-[#2EE6C5] focus:outline-none dark:border-white/15"
            />

            {queryError && (
              <div
                role="alert"
                className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs text-[#DC2626] dark:border-rose-500/35 dark:bg-rose-950/30 dark:text-rose-300"
              >
                <strong>SQL Error:</strong> {queryError}
              </div>
            )}
          </div>

          {/* Result Table */}
          <div className="glass-card space-y-3 rounded-2xl p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="tnum font-semibold text-[#08131A] dark:text-white">
                {rows.length} row{rows.length === 1 ? '' : 's'} returned
                {elapsedMs !== null ? ` in ${elapsedMs} ms` : ''}
                {rows.length > PREVIEW_CAP ? ` (showing first ${PREVIEW_CAP})` : ''}
              </div>
              <div className="flex gap-2 font-semibold">
                <button
                  type="button"
                  disabled={rows.length === 0}
                  onClick={exportCsv}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5E6] px-2.5 py-1 text-[#08131A] disabled:opacity-45 dark:border-white/15 dark:text-slate-200"
                >
                  <Download className="h-3.5 w-3.5" />
                  Export CSV
                </button>
                <button
                  type="button"
                  disabled={rows.length === 0}
                  onClick={exportJson}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5E6] px-2.5 py-1 text-[#08131A] disabled:opacity-45 dark:border-white/15 dark:text-slate-200"
                >
                  <Download className="h-3.5 w-3.5" />
                  Export JSON
                </button>
              </div>
            </div>

            {columns.length > 0 ? (
              <div className="max-h-[540px] w-full max-w-full overflow-auto rounded-xl border border-[#DCE5E6] dark:border-white/10">
                <table className="min-w-full divide-y divide-[#DCE5E6] text-left text-xs dark:divide-white/10">
                  <thead className="sticky top-0 bg-[#F5F8F8] dark:bg-[#0C1620]">
                    <tr>
                      {columns.map((c) => (
                        <th
                          key={c}
                          className="px-3 py-2 font-mono font-bold text-[#08131A] dark:text-slate-200"
                        >
                          {c}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#DCE5E6]/60 dark:divide-white/5">
                    {visibleRows.map((row, idx) => (
                      <tr key={idx} className="hover:bg-[#F5F8F8]/60 dark:hover:bg-white/[0.02]">
                        {columns.map((c) => (
                          <td
                            key={c}
                            className="tnum max-w-xs truncate px-3 py-1.5 font-mono text-[11px] text-[#3D515C] dark:text-slate-300"
                            title={formatCell(row[c])}
                          >
                            {formatCell(row[c])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="rounded-xl border border-dashed border-[#DCE5E6] p-6 text-center text-xs text-[#5A6F7B] dark:border-white/15 dark:text-slate-400">
                Execute a query above to inspect the live star-schema Parquet tables.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
