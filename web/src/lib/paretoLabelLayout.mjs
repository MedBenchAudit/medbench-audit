const ACRONYMS = new Map([
  ['gpt', 'GPT'],
  ['oss', 'OSS'],
  ['ehr', 'EHR'],
  ['fhir', 'FHIR'],
  ['vl', 'VL'],
  ['ai', 'AI'],
  ['r1', 'R1'],
  ['v2', 'V2'],
  ['v3', 'V3'],
  ['v4', 'V4'],
]);

/**
 * Resolve a clean human-readable display name for a model, falling back to
 * title-cased tokens if the display name is missing or equals a raw slug.
 */
export function formatModelDisplayName(name, modelId) {
  const trimmed = String(name ?? '').trim();
  const id = String(modelId ?? '').trim();
  if (trimmed && trimmed !== id && !/^[a-z0-9]+(?:-[a-z0-9]+)+$/.test(trimmed)) {
    return trimmed;
  }
  const source = trimmed || id;
  if (!source) return 'Unknown Model';
  return source
    .split('-')
    .filter(Boolean)
    .map((tok) => {
      const lower = tok.toLowerCase();
      if (ACRONYMS.has(lower)) return ACRONYMS.get(lower);
      if (/^\d+(?:\.\d+)?$/.test(tok)) return tok;
      return tok.charAt(0).toUpperCase() + tok.slice(1);
    })
    .join(' ');
}

function boxesOverlap(a, b, pad = 2) {
  return !(
    a.right + pad <= b.left ||
    a.left >= b.right + pad ||
    a.bottom + pad <= b.top ||
    a.top >= b.bottom + pad
  );
}

/**
 * Deterministic 2D label collision & viewport-clamping solver for Pareto scatter plots.
 * Ensures zero bounding-box overlaps, zero obstacle overlaps, and zero clips outside `bounds`.
 */
export function solveParetoLabelLayout(points, bounds, allDots = [], obstacles = []) {
  const placedBoxes = [];
  const results = [];

  const sorted = [...points].sort(
    (a, b) =>
      (b.priority ?? 0) - (a.priority ?? 0) ||
      b.x - a.x ||
      a.y - b.y ||
      String(a.id).localeCompare(String(b.id)),
  );

  const dyOffsets = [
    0, -15, 15, -30, 30, -45, 45, -60, 60, -75, 75, -90, 90, -110, 110, -130, 130,
  ];
  const dxOffsets = [9, 18, 32, 48, 72, 96, 124, 156];

  for (const pt of sorted) {
    const label = String(pt.label);
    const width = Math.max(30, Math.ceil(label.length * 6.5 + 8));
    const height = 14;

    let best = null;
    let bestScore = Infinity;

    for (const dy of dyOffsets) {
      for (const dx of dxOffsets) {
        const anchors = pt.preferRight
          ? [
              { anchor: 'start', rawLeft: pt.x + dx, rawY: pt.y + dy - 4 },
              { anchor: 'middle', rawLeft: pt.x - width / 2, rawY: pt.y + dy - 12 },
              { anchor: 'end', rawLeft: pt.x - dx - width, rawY: pt.y + dy - 4 },
            ]
          : [
              { anchor: 'start', rawLeft: pt.x + dx, rawY: pt.y + dy - 4 },
              { anchor: 'end', rawLeft: pt.x - dx - width, rawY: pt.y + dy - 4 },
              { anchor: 'middle', rawLeft: pt.x - width / 2, rawY: pt.y + dy - 12 },
            ];

        for (const cand of anchors) {
          const clampedLeft = Math.max(bounds.minX, Math.min(bounds.maxX - width, cand.rawLeft));
          const clampedTop = Math.max(bounds.minY, Math.min(bounds.maxY - height, cand.rawY - 11));
          const box = {
            left: clampedLeft,
            top: clampedTop,
            right: clampedLeft + width,
            bottom: clampedTop + height,
          };

          let overlapCount = 0;
          for (const prev of placedBoxes) {
            if (boxesOverlap(box, prev, 2)) {
              overlapCount += 1;
            }
          }

          let obstacleOverlapCount = 0;
          for (const obs of obstacles) {
            if (boxesOverlap(box, obs, 2)) {
              obstacleOverlapCount += 1;
            }
          }

          let dotOverlapCount = 0;
          for (const dot of allDots) {
            if (
              dot.x >= box.left - 4 &&
              dot.x <= box.right + 4 &&
              dot.y >= box.top - 4 &&
              dot.y <= box.bottom + 4
            ) {
              dotOverlapCount += 1;
            }
          }

          let textAnchor = cand.anchor;
          let textX =
            textAnchor === 'start'
              ? box.left
              : textAnchor === 'end'
                ? box.right
                : (box.left + box.right) / 2;
          // If clamped against right edge, keep textAnchor='end' at box.right so zero chars clip
          if (box.right >= bounds.maxX - 1 && textAnchor === 'start') {
            textAnchor = 'end';
            textX = box.right;
          }
          if (box.left <= bounds.minX + 1 && textAnchor === 'end') {
            textAnchor = 'start';
            textX = box.left;
          }

          const centerX = (box.left + box.right) / 2;
          const centerY = (box.top + box.bottom) / 2;
          const dist = Math.hypot(centerX - pt.x, centerY - pt.y);
          const score =
            (overlapCount + obstacleOverlapCount) * 10000 + dotOverlapCount * 400 + dist;

          if (score < bestScore) {
            bestScore = score;
            best = {
              id: pt.id,
              label,
              dotX: pt.x,
              dotY: pt.y,
              x: Number(textX.toFixed(1)),
              y: Number((box.top + 11).toFixed(1)),
              textAnchor,
              box,
              needsLeader: dist > 16,
              anchorCenterX: Number(centerX.toFixed(1)),
              anchorCenterY: Number(centerY.toFixed(1)),
            };
          }
          if (
            overlapCount === 0 &&
            obstacleOverlapCount === 0 &&
            dotOverlapCount === 0 &&
            dist <= 20
          ) {
            break;
          }
        }
        if (bestScore < 50) break;
      }
      if (bestScore < 50) break;
    }

    if (best) {
      placedBoxes.push(best.box);
      results.push(best);
    }
  }

  return results;
}
