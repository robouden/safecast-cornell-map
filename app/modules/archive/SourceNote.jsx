// SourceNote.jsx — where the hexagons come from (T-042 / M-04, T-048).
//
// <SourceNote build="20261023T174011Z" builtAt="2026-10-23T18:24:55Z" tileNote="..." windowLabel="2025" />
// Credits Safecast on every view (CC0), names the active window and says the values are derived.
import React from 'react';

const withB = (build) => (String(build).startsWith('b') ? String(build) : `b${build}`);

export default function SourceNote({ build, builtAt, tileNote, windowLabel = 'All years' }) {
  return (
    <div className="source-note" role="note" aria-label="Data source">
      <p>
        Historical hexagons · <span data-field="window">{windowLabel}</span>
        {build ? <> · build <span className="mono" data-field="build">{withB(build)}</span></> : null}
        {builtAt ? <> · built {String(builtAt).slice(0, 10)}</> : null}
      </p>
      <p>
        Values are derived from Safecast readings, not raw readings. Data:{' '}
        <a href="https://safecast.org" target="_blank" rel="noreferrer">Safecast</a> (CC0)
      </p>
      {tileNote ? <p className="tile-note" data-field="tile-note">{tileNote}</p> : null}
    </div>
  );
}
