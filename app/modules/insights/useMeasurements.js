// modules/insights/useMeasurements.js — load GET /measurements for a filter.
//
// State is { phase: 'loading' | 'ok' | 'error', data?, error? }. A new filter
// aborts the request in flight, so a slow old answer can never overwrite a
// newer one. There is no fallback: an API failure is phase 'error'.
import { useEffect, useState } from 'react';
import { fetchMeasurements } from '../lib/measurements.js';

export function useMeasurements({ start, end, unit }, { fetchImpl } = {}) {
  const [state, setState] = useState({ phase: 'loading' });

  useEffect(() => {
    const ctl = new AbortController();
    setState({ phase: 'loading' });
    fetchMeasurements({ start, end, unit }, { signal: ctl.signal, ...(fetchImpl ? { fetchImpl } : {}) })
      .then((data) => { if (!ctl.signal.aborted) setState({ phase: 'ok', data }); })
      .catch((error) => {
        if (ctl.signal.aborted || error?.name === 'AbortError') return;
        setState({ phase: 'error', error });
      });
    return () => ctl.abort();
  }, [start, end, unit, fetchImpl]);

  return state;
}
