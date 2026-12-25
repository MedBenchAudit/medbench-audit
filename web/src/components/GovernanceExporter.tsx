import { useEffect, useState } from 'react';

interface GovernanceSummary {
  schema_version: string;
  data_as_of: string;
  registry_tree_sha256: string;
  scope_disclaimer: string;
  hti5_regulatory_note: string;
  row_count: number;
  counts_by_pillar: Record<string, number>;
  block_b10_monitoring_template: Record<string, null>;
}

interface ModelItem {
  id: string;
  name: string;
  open_weight: boolean;
}

export default function GovernanceExporter() {
  const [gov, setGov] = useState<GovernanceSummary | null>(null);
  const [models, setModels] = useState<ModelItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');

  useEffect(() => {
    fetch('/api/v3/governance_crosswalk.json')
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => setGov(j))
      .catch(() => {});
    fetch('/api/v3/slices/compare.json')
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => {
        const list: ModelItem[] = j?.models ?? [];
        setModels(list);
        const qp =
          typeof window !== 'undefined'
            ? new URLSearchParams(window.location.search).get('model')
            : null;
        if (qp && list.some((m) => m.id === qp)) {
          setSelectedId(qp);
        } else if (list.length > 0) {
          setSelectedId(list[0].id);
        }
      })
      .catch(() => {});
  }, []);

  if (!gov) return null;

  const triggerDownload = (filename: string, content: string, mime: string) => {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleJsonDownload = () => {
    const model = models.find((m) => m.id === selectedId);
    const payload = {
      schema: 'coalition-for-health-ai/mc-schema-v0.2-preview',
      scope_disclaimer: gov.scope_disclaimer,
      hti5_regulatory_note: gov.hti5_regulatory_note,
      model: model ?? { id: selectedId },
      training_data_cutoff: 'Unknown / Not Provided by Upstream',
      local_deployment_drift: 'Unknown / Not Provided by Upstream',
      snapshot_date: gov.data_as_of,
      registry_tree_sha256: gov.registry_tree_sha256,
      block_b10_hospital_monitoring_template: gov.block_b10_monitoring_template,
    };
    triggerDownload(
      `governance-${selectedId || 'model'}.json`,
      JSON.stringify(payload, null, 2) + '\n',
      'application/json',
    );
  };

  const handleMdDownload = () => {
    const model = models.find((m) => m.id === selectedId);
    const md = [
      `# Post-HTI-5 Governance Dossier: ${model?.name ?? selectedId}`,
      '',
      `> **Disclaimer:** ${gov.scope_disclaimer}`,
      '',
      `- **Snapshot:** \`${gov.data_as_of}\` · **Schema:** \`${gov.schema_version}\``,
      `- **Registry Tree SHA-256:** \`${gov.registry_tree_sha256}\``,
      `- **Crosswalk Clauses Mapped:** \`${gov.row_count}\` across 7 assurance pillars`,
      '',
      '## HTI-5 Regulatory Note',
      gov.hti5_regulatory_note,
      '',
      '## Hospital-Fillable Monitoring Template (Block B10)',
      'Populate locally: monitoring_window, event_count, input_missingness_pct, label_latency_days, calibration_drift_ece, discrimination_drift_auroc, ai_human_disagreement_rate, escalation_count, harm_event_count, named_review_owner, corrective_action_trigger.',
      '',
    ].join('\n');
    triggerDownload(`governance-${selectedId || 'model'}.md`, md, 'text/markdown');
  };

  return (
    <section
      data-testid="post-hti5-governance-exporter"
      className="mt-8 space-y-4 rounded-2xl border border-[#DCE5E6] bg-white/90 p-5 sm:p-6 dark:border-slate-800 dark:bg-[#0B151E]/90"
    >
      <div className="space-y-1">
        <p className="text-xs font-bold uppercase tracking-wider text-[#076E64] dark:text-[#2EE6C5]">
          Post-HTI-5 Governance &amp; CHAI Model Card Exporter · v{gov.schema_version}
        </p>
        <h2 className="font-display text-lg font-extrabold text-[#08131A] sm:text-xl dark:text-white">
          7-Pillar Hospital RFP &amp; TRIPOD-LLM Dossier ({gov.row_count} Mapped Clauses)
        </h2>
        <p className="text-xs text-[#475569] dark:text-slate-400">
          {gov.scope_disclaimer}
        </p>
      </div>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <select
          aria-label="Select model for governance export"
          value={selectedId}
          onChange={(e) => setSelectedId(e.target.value)}
          className="min-h-[40px] w-full max-w-sm rounded-lg border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#08131A] dark:border-slate-700 dark:bg-[#0F1D2A] dark:text-white"
        >
          {models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name} ({m.open_weight ? 'Open' : 'API'})
            </option>
          ))}
        </select>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleJsonDownload}
            className="inline-flex min-h-[40px] items-center rounded-lg bg-[#0A8A7E] px-4 text-xs font-bold text-white hover:bg-[#076E64] dark:bg-[#2EE6C5] dark:text-[#061319]"
          >
            Download JSON
          </button>
          <button
            type="button"
            onClick={handleMdDownload}
            className="inline-flex min-h-[40px] items-center rounded-lg border border-[#0A8A7E]/40 px-4 text-xs font-bold text-[#076E64] hover:border-[#0A8A7E] dark:border-[#2EE6C5]/40 dark:text-[#2EE6C5]"
          >
            Download Markdown
          </button>
        </div>
      </div>
    </section>
  );
}
