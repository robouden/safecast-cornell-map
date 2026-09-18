const sensorListStyles = {
  rail: {
    width: '220px',
    minWidth: '220px',
    background: 'var(--surface-2)',
    borderRight: '1px solid var(--border)',
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden',
  },
  header: {
    padding: 'var(--space-3) var(--space-4)',
    borderBottom: '1px solid var(--border)',
    fontSize: 'var(--text-sm)',
    fontWeight: 600,
    color: 'var(--muted)',
    textTransform: 'uppercase',
    letterSpacing: '0.05em',
  },
  list: {
    flex: 1,
    overflowY: 'auto',
    padding: 'var(--space-2)',
  },
  item: {
    padding: 'var(--space-3)',
    borderRadius: 'var(--radius-md)',
    cursor: 'pointer',
    marginBottom: 'var(--space-1)',
    border: '1px solid transparent',
    transition: 'background 150ms, border-color 150ms',
  },
  itemActive: {
    background: 'var(--accent-muted)',
    borderColor: 'var(--accent)',
  },
  deviceId: {
    fontFamily: 'var(--font-mono)',
    fontSize: 'var(--text-sm)',
    fontWeight: 600,
  },
  meta: {
    fontSize: 'var(--text-xs)',
    color: 'var(--muted)',
    marginTop: '2px',
  },
};

function SensorList({ sensors, selectedId, onSelect }) {
  return (
    <nav style={sensorListStyles.rail} aria-label="Sensor devices">
      <div style={sensorListStyles.header}>Devices ({sensors.length})</div>
      <div style={sensorListStyles.list}>
        {sensors.map((sensor) => {
          const isActive = sensor.id === selectedId;
          return (
            <div
              key={sensor.id}
              role="button"
              tabIndex={0}
              style={{
                ...sensorListStyles.item,
                ...(isActive ? sensorListStyles.itemActive : {}),
              }}
              onClick={() => onSelect(sensor.id)}
              onKeyDown={(e) => { if (e.key === 'Enter') onSelect(sensor.id); }}
            >
              <div style={sensorListStyles.deviceId}>{sensor.id}</div>
              <div style={sensorListStyles.meta}>{sensor.type} · {sensor.lastReading}</div>
              <span className={`pill pill-${sensor.status}`} style={{ marginTop: 'var(--space-2)', display: 'inline-flex' }}>
                {sensor.statusLabel}
              </span>
            </div>
          );
        })}
      </div>
    </nav>
  );
}

window.SensorList = SensorList;
