const metricCardStyles = {
  card: {
    background: 'var(--card-bg)',
    border: '1px solid var(--card-border)',
    borderRadius: 'var(--radius-md)',
    padding: 'var(--space-4)',
    boxShadow: 'var(--shadow-sm)',
    minWidth: '160px',
  },
  label: {
    fontSize: 'var(--text-xs)',
    color: 'var(--muted)',
    textTransform: 'uppercase',
    letterSpacing: '0.05em',
    marginBottom: 'var(--space-1)',
  },
  value: {
    fontFamily: 'var(--font-mono)',
    fontSize: 'var(--text-2xl)',
    fontWeight: 600,
    fontVariantNumeric: 'tabular-nums',
  },
  unit: {
    fontSize: 'var(--text-sm)',
    color: 'var(--muted)',
    marginLeft: 'var(--space-1)',
  },
  footer: {
    fontSize: 'var(--text-xs)',
    color: 'var(--muted)',
    marginTop: 'var(--space-2)',
    borderTop: '1px solid var(--border)',
    paddingTop: 'var(--space-2)',
  },
};

function MetricCard({ label, value, unit, doseColor, footer, status }) {
  return (
    <article style={metricCardStyles.card} aria-label={label}>
      <div style={metricCardStyles.label}>{label}</div>
      <div>
        <span style={{ ...metricCardStyles.value, color: doseColor || 'var(--fg)' }}>{value}</span>
        {unit && <span style={metricCardStyles.unit}>{unit}</span>}
      </div>
      {status && (
        <span className={`pill pill-${status.type}`} style={{ marginTop: 'var(--space-2)', display: 'inline-flex' }}>
          {status.label}
        </span>
      )}
      {footer && <div style={metricCardStyles.footer}>{footer}</div>}
    </article>
  );
}

window.MetricCard = MetricCard;
