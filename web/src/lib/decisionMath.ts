export {
  gateFailures,
  normalizeFixedCriterion,
  rankModelsFixedIdealTopsis,
  simulateCascadeRouter,
  simulateClinicalTco,
} from './decisionMathCore.mjs';
export type {
  CascadeParams,
  CascadePoint,
  TcoParams,
  TcoResult,
  TopsisCriterionSpec,
  TopsisExcludedRow,
  TopsisFeasibleRow,
  TopsisFilterOptions,
  TopsisResult,
} from './decisionMathCore.d';

import type { TopsisCriterionSpec, TopsisFilterOptions } from './decisionMathCore.d';

export interface AdrExportInput {
  presetLabel: string;
  dataAsOf: string;
  treeSha256: string;
  filters: TopsisFilterOptions;
  criteria: TopsisCriterionSpec[];
  topFinalists: Array<{
    rank: number;
    modelName: string;
    modelId: string;
    paradigm: string;
    closeness: number;
    primaryScore: string;
    deploymentProfile: string;
  }>;
  excludedCount: number;
  sampleExcluded: Array<{ modelId: string; reasons: string[] }>;
  cascadeSummary?: string | null;
  tcoSummary?: string | null;
}

export function buildArchitectureDecisionRecordMarkdown(input: AdrExportInput): string {
  const lines: string[] = [
    `# Clinical AI Architecture Decision Record (ADR)`,
    ``,
    `- **Generated:** ${input.dataAsOf}`,
    `- **Policy Preset:** ${input.presetLabel}`,
    `- **Registry Tree SHA-256:** \`${input.treeSha256}\``,
    `- **Archive Citation:** Malhotra, C. (2026). *MedBench Audit*. Zenodo Concept DOI: \`10.5281/zenodo.25037360\` (https://medbenchaudit.org/decide/)`,
    ``,
    `## 1. Active Feasibility Gates`,
    `- HIPAA BAA Required: **${input.filters.requireHipaaBaa ? 'Yes' : 'No'}**`,
    `- Vision / Multimodal Required: **${input.filters.requireVision ? 'Yes' : 'No'}**`,
    `- FHIR / Tool Calling Required: **${input.filters.requireToolCalling ? 'Yes' : 'No'}**`,
    `- Minimum Evidence Tier: **${input.filters.minEvidenceTier ?? 'All (A-D)'}**`,
    `- Max VRAM/RAM: **${input.filters.maxVramGb ? `<= ${input.filters.maxVramGb} GB` : 'Any'}**`,
    `- Paradigm Filter: **${input.filters.paradigmFilter ?? 'all'}**`,
    ``,
    `## 2. Fixed-Ideal TOPSIS Criteria Weights`,
  ];

  for (const c of input.criteria) {
    lines.push(
      `- **${c.label ?? c.name}** (\`${c.name}\`, ${c.direction}): weight **${(c.weight * 100).toFixed(0)}%** [bounds: ${c.ideal_worst} .. ${c.ideal_best}]`,
    );
  }

  lines.push(``, `## 3. Top Shortlisted Candidates`);
  if (input.topFinalists.length === 0) {
    lines.push(`- _No candidates satisfied all active feasibility gates._`);
  } else {
    for (const f of input.topFinalists.slice(0, 3)) {
      lines.push(
        `${f.rank}. **${f.modelName}** (\`${f.modelId}\`, ${f.paradigm}) — Closeness **${f.closeness.toFixed(3)}** · ${f.primaryScore} · Profile: \`${f.deploymentProfile}\``,
      );
    }
  }

  lines.push(``, `## 4. Excluded Candidates (${input.excludedCount})`);
  for (const ex of input.sampleExcluded.slice(0, 8)) {
    lines.push(`- \`${ex.modelId}\`: ${ex.reasons.join(', ')}`);
  }
  if (input.excludedCount > 8) {
    lines.push(`- _...and ${input.excludedCount - 8} additional excluded candidates._`);
  }

  if (input.cascadeSummary) {
    lines.push(``, `## 5. Cascade Routing Simulation`, input.cascadeSummary);
  }
  if (input.tcoSummary) {
    lines.push(``, `## 6. Clinical Net Benefit TCO`, input.tcoSummary);
  }

  lines.push(
    ``,
    `---`,
    `_Methodological Caveat: Benchmark integrity axis ratings are currently single-rater audited with a blinded dual-coding IRR protocol queued prior to peer review (https://medbenchaudit.org/disputes/)._`,
  );
  return lines.join('\n');
}
