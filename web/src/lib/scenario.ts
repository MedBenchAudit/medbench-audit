export type OpenWeightOption = null | 'all' | 8 | 24 | 80;

export interface ScenarioFlags {
  excludeSaturated: boolean;
  excludeContaminated: boolean;
  independentOnly: boolean;
  includeUnverified: boolean;
  openWeight: OpenWeightOption;
}

export function buildScenarioKey(flags: ScenarioFlags): string {
  const ow = flags.openWeight === null ? 'off' : String(flags.openWeight);
  return (
    `es${flags.excludeSaturated ? 1 : 0}` +
    `-ec${flags.excludeContaminated ? 1 : 0}` +
    `-io${flags.independentOnly ? 1 : 0}` +
    `-iu${flags.includeUnverified ? 1 : 0}` +
    `-ow-${ow}`
  );
}
