const { useState } = React;

function Sidebar({ collapsed, onToggle, layers, activeLayers, onLayerToggle }) {
  const sidebarStyles = {
    sidebar: {
      width: collapsed ? '48px' : '240px',
      minWidth: collapsed ? '48px' : '240px',
      background: 'var(--surface)',
      borderRight: '1px solid var(--border)',
      display: 'flex',
      flexDirection: 'column',
      transition: 'width 250ms cubic-bezier(0.4,0,0.2,1)',
      overflow: 'hidden',
    },
    header: {
      padding: 'var(--space-3) var(--space-4)',
      borderBottom: '1px solid var(--border)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: collapsed ? 'center' : 'space-between',
      minHeight: '52px',
    },
    title: {
      fontSize: 'var(--text-sm)',
      fontWeight: 600,
      textTransform: 'uppercase',
      letterSpacing: '0.06em',
      color: 'var(--muted)',
      display: collapsed ? 'none' : 'block',
    },
    toggleBtn: {
      background: 'transparent',
      border: '1px solid var(--border)',
      borderRadius: 'var(--radius-sm)',
      padding: 'var(--space-1) var(--space-2)',
      cursor: 'pointer',
      color: 'var(--fg)',
      fontSize: 'var(--text-sm)',
      minWidth: '32px',
      minHeight: '32px',
    },
    section: {
      padding: 'var(--space-3) var(--space-4)',
      flex: 1,
      overflowY: 'auto',
    },
    layerItem: {
      display: 'flex',
      alignItems: 'center',
      gap: 'var(--space-2)',
      padding: 'var(--space-2) 0',
      cursor: 'pointer',
      fontSize: 'var(--text-sm)',
    },
    checkbox: {
      width: '16px',
      height: '16px',
      accentColor: 'var(--accent)',
    },
  };

  return (
    <aside style={sidebarStyles.sidebar} aria-label="Layer controls">
      <div style={sidebarStyles.header}>
        {!collapsed && <span style={sidebarStyles.title}>Layers</span>}
        <button type="button" style={sidebarStyles.toggleBtn} onClick={onToggle} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          {collapsed ? '›' : '‹'}
        </button>
      </div>
      {!collapsed && (
        <div style={sidebarStyles.section}>
          {layers.map((layer) => (
            <label key={layer.id} style={sidebarStyles.layerItem}>
              <input
                type="checkbox"
                style={sidebarStyles.checkbox}
                checked={activeLayers.includes(layer.id)}
                onChange={() => onLayerToggle(layer.id)}
              />
              <span>{layer.label}</span>
            </label>
          ))}
        </div>
      )}
    </aside>
  );
}

window.Sidebar = Sidebar;
