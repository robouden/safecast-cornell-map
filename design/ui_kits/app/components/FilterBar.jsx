const { useState } = React;

const filterBarStyles = {
  bar: {
    display: 'flex',
    alignItems: 'center',
    gap: 'var(--space-3)',
    padding: 'var(--space-3) var(--space-4)',
    background: 'var(--surface)',
    borderBottom: '1px solid var(--border)',
    flexWrap: 'wrap',
  },
  searchWrap: {
    flex: '1 1 200px',
    maxWidth: '360px',
  },
  selectGroup: {
    display: 'flex',
    gap: 'var(--space-2)',
    alignItems: 'center',
  },
  select: {
    padding: 'var(--space-2) var(--space-3)',
    fontSize: 'var(--text-sm)',
    border: '1px solid var(--border)',
    borderRadius: 'var(--radius-md)',
    background: 'var(--surface)',
    color: 'var(--fg)',
  },
  themeBtn: {
    marginLeft: 'auto',
    background: 'var(--control-bg)',
    border: '1px solid var(--border)',
    borderRadius: 'var(--radius-sm)',
    padding: 'var(--space-2) var(--space-3)',
    cursor: 'pointer',
    fontSize: 'var(--text-sm)',
    color: 'var(--fg)',
    minHeight: '36px',
  },
};

function FilterBar({ unit, onUnitChange, scheme, onSchemeChange, onSearch, theme, onThemeToggle }) {
  const [query, setQuery] = useState('');

  function handleSubmit(e) {
    e.preventDefault();
    onSearch(query);
  }

  return (
    <header style={filterBarStyles.bar}>
      <form style={filterBarStyles.searchWrap} onSubmit={handleSubmit}>
        <input
          className="input"
          type="search"
          placeholder="Search location or coordinates"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Search location"
          style={{ fontSize: 'var(--text-sm)', padding: 'var(--space-2) var(--space-3)' }}
        />
      </form>
      <div style={filterBarStyles.selectGroup}>
        <select
          style={filterBarStyles.select}
          value={unit}
          onChange={(e) => onUnitChange(e.target.value)}
          aria-label="Unit"
        >
          <option value="uSv">µSv/h</option>
          <option value="uR">µR/h</option>
        </select>
        <select
          style={filterBarStyles.select}
          value={scheme}
          onChange={(e) => onSchemeChange(e.target.value)}
          aria-label="Color scheme"
        >
          <option value="safecast">Safecast scientific</option>
          <option value="chicha">Chicha safety</option>
        </select>
      </div>
      <button type="button" style={filterBarStyles.themeBtn} onClick={onThemeToggle} aria-label="Toggle theme">
        {theme === 'dark' ? '☀ Light' : '☾ Dark'}
      </button>
    </header>
  );
}

window.FilterBar = FilterBar;
