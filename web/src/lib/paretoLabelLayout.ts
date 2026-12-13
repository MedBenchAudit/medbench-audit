import {
  formatModelDisplayName as formatDisplayNameJs,
  solveParetoLabelLayout as solveLayoutJs,
} from './paretoLabelLayout.mjs';

export interface ParetoLabelInput {
  id: string;
  label: string;
  x: number;
  y: number;
  priority?: number;
  preferRight?: boolean;
}

export interface ParetoLayoutBounds {
  minX: number;
  maxX: number;
  minY: number;
  maxY: number;
}

export interface ParetoObstacleBox {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

export interface ParetoPlacedLabel {
  id: string;
  label: string;
  dotX: number;
  dotY: number;
  x: number;
  y: number;
  textAnchor: 'start' | 'middle' | 'end';
  box: { left: number; top: number; right: number; bottom: number };
  needsLeader: boolean;
  anchorCenterX: number;
  anchorCenterY: number;
}

export function formatModelDisplayName(name: string | null | undefined, modelId: string): string {
  return formatDisplayNameJs(name, modelId);
}

export function solveParetoLabelLayout(
  points: ParetoLabelInput[],
  bounds: ParetoLayoutBounds,
  allDots: Array<{ x: number; y: number }> = [],
  obstacles: ParetoObstacleBox[] = [],
): ParetoPlacedLabel[] {
  return solveLayoutJs(points, bounds, allDots, obstacles) as ParetoPlacedLabel[];
}
