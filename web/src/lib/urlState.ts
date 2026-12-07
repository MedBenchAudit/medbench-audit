export function readParams(): URLSearchParams {
  if (typeof window === 'undefined') {
    return new URLSearchParams();
  }
  return new URLSearchParams(window.location.search);
}

export function writeParams(
  updates: Record<string, string | null | undefined>,
  defaults: Record<string, string> = {},
): void {
  if (typeof window === 'undefined') return;
  const params = new URLSearchParams(window.location.search);
  for (const [key, val] of Object.entries(updates)) {
    if (val === null || val === undefined || val === '' || val === defaults[key]) {
      params.delete(key);
    } else {
      params.set(key, val);
    }
  }
  const qs = params.toString();
  const next = `${window.location.pathname}${qs ? `?${qs}` : ''}${window.location.hash}`;
  window.history.replaceState(null, '', next);
}
