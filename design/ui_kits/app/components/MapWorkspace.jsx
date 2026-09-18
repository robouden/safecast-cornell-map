const { MetricCard } = window;

const mapWorkspaceStyles = {
  workspace: {
    flex: 1,
    position: 'relative',
    background: 'var(--bg)',
    overflow: 'hidden',
    display: 'flex',
    flexDirection: 'column',
  },
  mapCanvas: {
    flex: 1,
    position: 'relative',
    background: 'linear-gradient(160deg, oklch(94% 0.02 230) 0%, oklch(88% 0.04 250) 50%, oklch(92% 0.03 200) 100%)',
    minHeight: '320px',
  },
  mapGrid: {
    position: 'absolute',
    inset: 0,
    backgroundImage: 'linear-gradient(oklch(0% 0 0 / 0.04) 1px, transparent 1px), linear-gradient(90deg, oklch(0% 0 0 / 0.04) 1px, transparent 1px)',
    backgroundSize: '40px 40px',
  },
  markers: {
    position: 'absolute',
    inset: 0,
  },
  marker: {
    position: 'absolute',
    width: '14px',
    height: '14px',
    borderRadius: '50%',
    border: '2px solid white',
    boxShadow: 'var(--shadow-sm)',
    cursor: 'pointer',
    transition: 'transform 150ms',
  },
  metrics: {
    position: 'absolute',
    top: 'var(--space-4)',
    left: 'var(--space-4)',
    display: 'flex',
    gap: 'var(--space-3)',
    flexWrap: 'wrap',
    zIndex: 10,
  },
  legend: {
    position: 'absolute',
    bottom: 'var(--space-5)',
    right: 'var(--space-4)',
    display: 'flex',
    gap: 'var(--space-2)',
    background: 'var(--control-bg)',
    border: '1px solid var(--border)',
    borderRadius: 'var(--radius-sm)',
    padding: 'var(--space-2)',
    boxShadow: 'var(--shadow-sm)',
    zIndex: 10,
  },
  attribution: {
    position: 'absolute',
    bottom: 'var(--space-2)',
    left: 'var(--space-4)',
    fontSize: 'var(--text-xs)',
    color: 'var(--muted)',
    zIndex: 10,
  },
};

const MARKER_COLORS = [
  'var(--dose-2)', 'var(--dose-4)', 'var(--dose-6)', 'var(--dose-8)',
  'var(--dose-3)', 'var(--dose-5)', 'var(--dose-7)', 'var(--dose-10)',
];

function MapWorkspace({ metrics, markers, selectedMarker, onMarkerSelect }) {
  return (
    <main style={mapWorkspaceStyles.workspace} aria-label="Radiation map">
      <div style={mapWorkspaceStyles.mapCanvas}>
        <div style={mapWorkspaceStyles.mapGrid} aria-hidden="true" />
        <div style={mapWorkspaceStyles.markers}>
          {markers.map((m, i) => (
            <button
              key={m.id}
              type="button"
              aria-label={`Measurement ${m.value} µSv/h`}
              style={{
                ...mapWorkspaceStyles.marker,
                left: m.x + '%',
                top: m.y + '%',
                background: MARKER_COLORS[i % MARKER_COLORS.length],
                transform: selectedMarker === m.id ? 'scale(1.4)' : 'scale(1)',
                outline: selectedMarker === m.id ? '2px solid var(--accent)' : 'none',
              }}
              onClick={() => onMarkerSelect(m.id)}
            />
          ))}
        </div>
        <div style={mapWorkspaceStyles.metrics}>
          {metrics.map((m) => (
            <MetricCard key={m.label} {...m} />
          ))}
        </div>
        <div style={mapWorkspaceStyles.legend} aria-label="Dose legend">
          <div className="radiation-gradient" style={{ height: '120px' }} />
          <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', fontSize: 'var(--text-xs)', color: 'var(--muted)', fontFamily: 'var(--font-mono)' }}>
            <span>10+</span>
            <span>1.0</span>
            <span>0.1</span>
            <span>0.03 µSv/h</span>
          </div>
        </div>
        <div style={mapWorkspaceStyles.attribution}>
          Data: <a href="https://safecast.org" style={{ color: 'var(--link)' }}>Safecast</a> · CC0
        </div>
      </div>
    </main>
  );
}

window.MapWorkspace = MapWorkspace;
