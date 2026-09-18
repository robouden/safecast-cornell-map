const { useState, useEffect } = React;
const { Sidebar, SensorList, MapWorkspace, FilterBar, ChatArea } = window;

const LAYERS = [
  { id: 'measurements', label: 'Measurements' },
  { id: 'realtime', label: 'Realtime sensors' },
  { id: 'heatmap', label: 'Heatmap overlay' },
  { id: 'countries', label: 'Country boundaries' },
];

const SENSORS = [
  { id: 'bGeigie-7318', type: 'car', lastReading: '0.142 µSv/h', status: 'success', statusLabel: 'Live' },
  { id: 'bGeigie-712', type: 'walk', lastReading: '0.089 µSv/h', status: 'success', statusLabel: 'Live' },
  { id: 'AirSensor-02', type: 'fixed', lastReading: '0.065 µSv/h', status: 'info', statusLabel: 'Idle' },
  { id: 'bGeigie-78017', type: 'car', lastReading: '—', status: 'danger', statusLabel: 'Offline' },
];

const MARKERS = [
  { id: 'm1', x: 25, y: 30, value: 0.08 },
  { id: 'm2', x: 45, y: 55, value: 0.14 },
  { id: 'm3', x: 62, y: 38, value: 0.31 },
  { id: 'm4', x: 78, y: 62, value: 0.52 },
  { id: 'm5', x: 35, y: 72, value: 0.11 },
];

const appShellStyles = {
  shell: {
    display: 'flex',
    flexDirection: 'column',
    height: '100vh',
    overflow: 'hidden',
  },
  nav: {
    display: 'flex',
    alignItems: 'center',
    gap: 'var(--space-3)',
    padding: 'var(--space-3) var(--space-4)',
    background: 'var(--surface)',
    borderBottom: '1px solid var(--border)',
  },
  logo: {
    width: '32px',
    height: '32px',
    borderRadius: 'var(--radius-md)',
  },
  brand: {
    fontSize: 'var(--text-md)',
    fontWeight: 600,
  },
  brandSub: {
    fontSize: 'var(--text-xs)',
    color: 'var(--muted)',
  },
  navTabs: {
    display: 'flex',
    gap: 'var(--space-1)',
    marginLeft: 'auto',
  },
  navTab: {
    padding: 'var(--space-2) var(--space-4)',
    fontSize: 'var(--text-sm)',
    fontWeight: 500,
    border: '1px solid var(--border)',
    borderRadius: 'var(--radius-md)',
    background: 'transparent',
    color: 'var(--muted)',
    cursor: 'pointer',
    minHeight: '36px',
  },
  navTabActive: {
    background: 'var(--accent)',
    color: '#ffffff',
    borderColor: 'var(--accent)',
  },
  body: {
    display: 'flex',
    flex: 1,
    overflow: 'hidden',
  },
  mainCol: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden',
  },
  chatCol: {
    flex: 1,
    overflow: 'hidden',
  },
};

function App() {
  const [view, setView] = useState('map');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [activeLayers, setActiveLayers] = useState(['measurements', 'realtime']);
  const [selectedSensor, setSelectedSensor] = useState('bGeigie-7318');
  const [selectedMarker, setSelectedMarker] = useState(null);
  const [unit, setUnit] = useState('uSv');
  const [scheme, setScheme] = useState('safecast');
  const [theme, setTheme] = useState('light');

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  function handleLayerToggle(id) {
    setActiveLayers((prev) =>
      prev.includes(id) ? prev.filter((l) => l !== id) : [...prev, id]
    );
  }

  const metrics = [
    {
      label: 'Selected dose',
      value: '0.142',
      unit: 'µSv/h',
      doseColor: 'var(--dose-4)',
      footer: 'bGeigie-7318 · captured 2m ago',
      status: { type: 'success', label: 'Background' },
    },
    {
      label: 'Area mean',
      value: '0.118',
      unit: 'µSv/h',
      doseColor: 'var(--dose-3)',
      footer: '847 measurements in view',
    },
    {
      label: 'Sensors live',
      value: '3',
      unit: '/ 4',
      footer: 'Updated every 60s',
      status: { type: 'info', label: 'Realtime' },
    },
  ];

  return (
    <div style={appShellStyles.shell}>
      <nav style={appShellStyles.nav}>
        <img src="../../assets/safecast-logo-squared.png" alt="" style={appShellStyles.logo} />
        <div>
          <div style={appShellStyles.brand}>Safecast Map</div>
          <div style={appShellStyles.brandSub}>Real-time radiation mapping</div>
        </div>
        <div style={appShellStyles.navTabs} role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={view === 'map'}
            style={{
              ...appShellStyles.navTab,
              ...(view === 'map' ? appShellStyles.navTabActive : {}),
            }}
            onClick={() => setView('map')}
          >
            Map
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === 'assistant'}
            style={{
              ...appShellStyles.navTab,
              ...(view === 'assistant' ? appShellStyles.navTabActive : {}),
            }}
            onClick={() => setView('assistant')}
          >
            Assistant
          </button>
        </div>
      </nav>

      {view === 'map' ? (
        <>
          <FilterBar
            unit={unit}
            onUnitChange={setUnit}
            scheme={scheme}
            onSchemeChange={setScheme}
            onSearch={(q) => console.log('Search:', q)}
            theme={theme}
            onThemeToggle={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
          />
          <div style={appShellStyles.body}>
            <Sidebar
              collapsed={sidebarCollapsed}
              onToggle={() => setSidebarCollapsed((c) => !c)}
              layers={LAYERS}
              activeLayers={activeLayers}
              onLayerToggle={handleLayerToggle}
            />
            <SensorList
              sensors={SENSORS}
              selectedId={selectedSensor}
              onSelect={setSelectedSensor}
            />
            <div style={appShellStyles.mainCol}>
              <MapWorkspace
                metrics={metrics}
                markers={MARKERS}
                selectedMarker={selectedMarker}
                onMarkerSelect={setSelectedMarker}
              />
            </div>
          </div>
        </>
      ) : (
        <div style={appShellStyles.chatCol}>
          <ChatArea logoSrc="../../assets/safecast-logo-squared.png" />
        </div>
      )}
    </div>
  );
}

window.App = App;
