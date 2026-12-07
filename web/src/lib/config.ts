import type { AxisKey, Tier } from './types';

export const REPO_URL =
  import.meta.env.PUBLIC_REPO_URL ?? 'https://github.com/MedBenchAudit/medbench-audit';

export const SITE_URL =
  import.meta.env.PUBLIC_SITE_URL ?? 'https://medbenchaudit.org';

export const SHOW_DRAFTS = import.meta.env.PUBLIC_SHOW_DRAFT_INDICATORS !== 'false';

export const DISAMBIGUATION =
  "MedBench Audit is an independent open-science meta-evaluation observatory auditing clinical AI benchmarks worldwide. It is not affiliated with Shanghai AI Lab's MedBench benchmark suite, Microsoft's healthcare-ai-model-evaluator, or any AI model developer.";

export const TIER_STYLES: Record<
  Tier,
  { fg: string; bg: string; border: string; hex: string; darkHex: string }
> = {
  S: {
    fg: 'text-[#059669] dark:text-emerald-300',
    bg: 'bg-[#ECFDF5] dark:bg-emerald-950/60',
    border: 'border-[#A7F3D0] dark:border-emerald-500/35',
    hex: '#059669',
    darkHex: '#34D399',
  },
  A: {
    fg: 'text-[#0D9488] dark:text-teal-300',
    bg: 'bg-[#F0FDFA] dark:bg-teal-950/60',
    border: 'border-[#99F6E4] dark:border-teal-500/35',
    hex: '#0D9488',
    darkHex: '#2DD4BF',
  },
  B: {
    fg: 'text-[#2563EB] dark:text-sky-300',
    bg: 'bg-[#EFF6FF] dark:bg-sky-950/60',
    border: 'border-[#BFDBFE] dark:border-sky-500/35',
    hex: '#2563EB',
    darkHex: '#38BDF8',
  },
  C: {
    fg: 'text-[#D97706] dark:text-amber-300',
    bg: 'bg-[#FFFBEB] dark:bg-amber-950/60',
    border: 'border-[#FDE68A] dark:border-amber-500/35',
    hex: '#D97706',
    darkHex: '#FBBF24',
  },
  D: {
    fg: 'text-[#DC2626] dark:text-rose-300',
    bg: 'bg-[#FEF2F2] dark:bg-rose-950/60',
    border: 'border-[#FECACA] dark:border-rose-500/35',
    hex: '#DC2626',
    darkHex: '#FB7185',
  },
};

export const AXIS_META: Array<{ key: AxisKey; label: string; short: string; weight: number }> = [
  { key: 'privacy', label: 'Privacy & Leak Resistance', short: 'Priv', weight: 0.25 },
  { key: 'originality', label: 'Originality & Clinical Realism', short: 'Orig', weight: 0.2 },
  { key: 'freshness', label: 'Freshness & Guideline Currency', short: 'Fresh', weight: 0.15 },
  { key: 'grading', label: 'Grading & Judge Validity', short: 'Grade', weight: 0.2 },
  { key: 'safety', label: 'Safety & Harm Sensitivity', short: 'Safe', weight: 0.1 },
  { key: 'scope', label: 'Scope & Statistical Rigor', short: 'Scope', weight: 0.1 },
];

export const NEUTRAL_HARNESS_LINKS: Record<string, { label: string; url: string }> = {
  inspect_ai: { label: 'Inspect AI', url: 'https://inspect.aisi.org.uk/' },
  lm_eval_harness: {
    label: 'lm-evaluation-harness',
    url: 'https://github.com/EleutherAI/lm-evaluation-harness',
  },
  helm: { label: 'Stanford HELM', url: 'https://crfm.stanford.edu/helm/' },
};
