import compiledRaw from '../data/compiled.json';
import type { CompiledData } from './types';

export const compiled = compiledRaw as unknown as CompiledData;
