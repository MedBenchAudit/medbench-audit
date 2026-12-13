const TIER_ORDER = { A: 4, B: 3, C: 2, D: 1 };

function roundTo(val, digits) {
  const factor = 10 ** digits;
  return Math.round((val + Number.EPSILON) * factor) / factor;
}

export function normalizeFixedCriterion(value, spec) {
  const span = spec.ideal_best - spec.ideal_worst;
  if (span === 0) return 1.0;
  const raw =
    spec.direction === 'benefit'
      ? (value - spec.ideal_worst) / span
      : (spec.ideal_worst - value) / span;
  return Math.max(0.0, Math.min(1.0, raw));
}

export function gateFailures(cand, options = {}) {
  const {
    requireHipaaBaa = false,
    requireVision = false,
    requireToolCalling = false,
    maxVramGb = null,
    minEvidenceTier = null,
    paradigmFilter = 'all',
  } = options;

  const reasons = [];
  if (
    requireHipaaBaa &&
    cand.hipaa_baa_posture !== 'enterprise_api' &&
    cand.hipaa_baa_posture !== 'self_host_only'
  ) {
    reasons.push('missing_hipaa_baa');
  }
  if (requireVision && !cand.vision_capable) {
    reasons.push('missing_vision');
  }
  if (requireToolCalling && !cand.tool_calling_capable) {
    reasons.push('missing_tool_calling');
  }
  if (maxVramGb !== null && maxVramGb !== undefined) {
    const vram = cand.vram_gb;
    if (!cand.open_weight || vram === null || vram === undefined || Number(vram) > maxVramGb) {
      reasons.push(`exceeds_max_vram_${maxVramGb}gb`);
    }
  }
  if (minEvidenceTier !== null && minEvidenceTier !== undefined) {
    const tier = cand.evidence_tier;
    if (!(tier in TIER_ORDER) || TIER_ORDER[tier] < TIER_ORDER[minEvidenceTier]) {
      reasons.push(`below_min_evidence_tier_${minEvidenceTier}`);
    }
  }
  if (paradigmFilter && paradigmFilter !== 'all') {
    const p = cand.model_paradigm ?? 'generative_llm';
    if (p !== paradigmFilter) {
      reasons.push(`excluded_paradigm_${p}`);
    }
  }
  return reasons;
}

export function rankModelsFixedIdealTopsis(candidates, criteria, options = {}) {
  const totalW = criteria.reduce((acc, c) => acc + Math.max(0, Number(c.weight)), 0);
  const normWeights = criteria.map((c) =>
    totalW > 0 ? Math.max(0, Number(c.weight)) / totalW : 0.0,
  );

  const feasible = [];
  const excluded = [];

  for (const cand of candidates) {
    const mid = String(cand.model_id);
    const reasons = gateFailures(cand, options);
    for (const c of criteria) {
      if (cand[c.name] === null || cand[c.name] === undefined) {
        reasons.push(`missing_criterion_${c.name}`);
      }
    }

    if (reasons.length > 0) {
      excluded.push({ model_id: mid, reasons });
      continue;
    }

    /** @type {Record<string, number>} */
    const normalized = {};
    let dPosSq = 0.0;
    let dNegSq = 0.0;

    for (let i = 0; i < criteria.length; i += 1) {
      const spec = criteria[i];
      const w = normWeights[i];
      const nv = normalizeFixedCriterion(Number(cand[spec.name]), spec);
      normalized[spec.name] = roundTo(nv, 4);
      dPosSq += (w * (1.0 - nv)) ** 2;
      dNegSq += (w * nv) ** 2;
    }

    const dPos = Math.sqrt(dPosSq);
    const dNeg = Math.sqrt(dNegSq);
    const denom = dPos + dNeg;
    const closeness = denom > 0.0 ? dNeg / denom : 0.0;

    feasible.push({
      rank: 0,
      model_id: mid,
      closeness: roundTo(closeness, 6),
      d_pos: roundTo(dPos, 6),
      d_neg: roundTo(dNeg, 6),
      normalized,
    });
  }

  feasible.sort((a, b) => b.closeness - a.closeness || a.model_id.localeCompare(b.model_id));
  feasible.forEach((row, idx) => {
    row.rank = idx + 1;
  });
  excluded.sort((a, b) => a.model_id.localeCompare(b.model_id));

  return { feasible_ranked: feasible, excluded };
}

export function simulateClinicalTco(params) {
  const {
    monthly_tasks,
    accuracy_pct,
    flag_rate_pct,
    clinician_review_cost_usd,
    input_tokens_per_task = 0,
    answer_tokens_per_task = 0,
    reasoning_tokens_per_task = 0,
    input_cost_per_1m_usd = null,
    output_cost_per_1m_usd = null,
    gpu_count = null,
    gpu_hourly_usd = null,
    hours_per_month = 730.0,
  } = params;

  if (monthly_tasks < 1) throw new Error('monthly_tasks must be >= 1');
  if (accuracy_pct < 0 || accuracy_pct > 100) {
    throw new Error('accuracy_pct must be within [0.0, 100.0]');
  }
  if (flag_rate_pct < 0 || flag_rate_pct > 100) {
    throw new Error('flag_rate_pct must be within [0.0, 100.0]');
  }
  if (clinician_review_cost_usd < 0) {
    throw new Error('clinician_review_cost_usd must be >= 0.0');
  }

  let reasoningCostUsd = 0.0;
  let monthlyInference = 0.0;

  if (gpu_count !== null && gpu_count !== undefined && gpu_hourly_usd !== null && gpu_hourly_usd !== undefined) {
    if (gpu_count < 1 || gpu_hourly_usd < 0 || hours_per_month <= 0) {
      throw new Error('Invalid GPU parameters');
    }
    monthlyInference = Number(gpu_count) * Number(gpu_hourly_usd) * Number(hours_per_month);
  } else if (
    input_cost_per_1m_usd !== null &&
    input_cost_per_1m_usd !== undefined &&
    output_cost_per_1m_usd !== null &&
    output_cost_per_1m_usd !== undefined
  ) {
    if (input_cost_per_1m_usd < 0 || output_cost_per_1m_usd < 0) {
      throw new Error('API token prices must be >= 0.0');
    }
    const inCost =
      ((monthly_tasks * Math.max(0, input_tokens_per_task)) / 1_000_000.0) *
      input_cost_per_1m_usd;
    const ansCost =
      ((monthly_tasks * Math.max(0, answer_tokens_per_task)) / 1_000_000.0) *
      output_cost_per_1m_usd;
    reasoningCostUsd =
      ((monthly_tasks * Math.max(0, reasoning_tokens_per_task)) / 1_000_000.0) *
      output_cost_per_1m_usd;
    monthlyInference = inCost + ansCost + reasoningCostUsd;
  } else {
    throw new Error('Provide either API token rates or GPU hourly hosting rates');
  }

  const monthlyReview = monthly_tasks * (flag_rate_pct / 100.0) * clinician_review_cost_usd;
  const monthlyTotal = monthlyInference + monthlyReview;
  const costPerTask = monthlyTotal / monthly_tasks;
  const correctTasks = monthly_tasks * (accuracy_pct / 100.0);
  const costPerCorrect = correctTasks > 0 ? roundTo(monthlyTotal / correctTasks, 6) : null;
  const reasoningShare =
    monthlyInference > 0 ? roundTo((reasoningCostUsd / monthlyInference) * 100.0, 4) : 0.0;

  return {
    monthly_inference_cost_usd: roundTo(monthlyInference, 4),
    monthly_clinician_review_cost_usd: roundTo(monthlyReview, 4),
    monthly_total_cost_usd: roundTo(monthlyTotal, 4),
    cost_per_task_usd: roundTo(costPerTask, 6),
    cost_per_correct_decision_usd: costPerCorrect,
    reasoning_token_cost_share_pct: reasoningShare,
  };
}

export function simulateCascadeRouter(params) {
  const {
    tier1_accuracy_pct,
    tier1_cost_per_task_usd,
    tier2_accuracy_pct,
    tier2_cost_per_task_usd,
    escalation_rates,
    router_selectivity = 0.5,
  } = params;

  if (
    tier1_accuracy_pct < 0 ||
    tier1_accuracy_pct > 100 ||
    tier2_accuracy_pct < 0 ||
    tier2_accuracy_pct > 100
  ) {
    throw new Error('Accuracies must be within [0.0, 100.0]');
  }
  if (tier1_cost_per_task_usd < 0 || tier2_cost_per_task_usd < 0) {
    throw new Error('Costs per task must be >= 0.0');
  }
  if (router_selectivity < 0 || router_selectivity > 1) {
    throw new Error('router_selectivity must be within [0.0, 1.0]');
  }

  const a1 = tier1_accuracy_pct / 100.0;
  const a2 = tier2_accuracy_pct / 100.0;
  const err1 = 1.0 - a1;

  return escalation_rates.map((esc) => {
    if (esc < 0 || esc > 1) {
      throw new Error('Each escalation rate must be within [0.0, 1.0]');
    }
    const randomBlended = (1.0 - esc) * a1 + esc * a2;
    const oracleBlended = esc <= err1 ? a1 + esc * a2 : 1.0 - esc + esc * a2;
    const blendedAccPct =
      ((1.0 - router_selectivity) * randomBlended + router_selectivity * oracleBlended) * 100.0;
    const blendedCost = tier1_cost_per_task_usd + esc * tier2_cost_per_task_usd;

    const savingsPct =
      tier2_cost_per_task_usd > 0
        ? roundTo(((tier2_cost_per_task_usd - blendedCost) / tier2_cost_per_task_usd) * 100.0, 4)
        : null;
    const retentionPct =
      tier2_accuracy_pct > 0 ? roundTo((blendedAccPct / tier2_accuracy_pct) * 100.0, 4) : null;

    return {
      escalation_rate: roundTo(esc, 4),
      blended_accuracy_pct: roundTo(blendedAccPct, 4),
      blended_cost_per_task_usd: roundTo(blendedCost, 6),
      cost_savings_vs_tier2_pct: savingsPct,
      accuracy_retention_vs_tier2_pct: retentionPct,
    };
  });
}
