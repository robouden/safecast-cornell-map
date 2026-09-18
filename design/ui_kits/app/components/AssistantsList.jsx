const { useState } = React;

const listStyles = {
  rail: {
    width: '240px',
    flexShrink: 0,
    display: 'flex',
    flexDirection: 'column',
    background: 'var(--chat-bg, #1a1e24)',
    borderRight: '1px solid var(--chat-border, #2e3540)',
    overflow: 'hidden',
  },
  header: {
    padding: 'var(--space-4)',
    borderBottom: '1px solid var(--chat-border, #2e3540)',
    fontSize: 'var(--text-sm)',
    fontWeight: 600,
    color: 'var(--chat-text, #e4e8ef)',
  },
  list: {
    flex: 1,
    overflowY: 'auto',
    padding: 'var(--space-2)',
  },
  item: {
    display: 'block',
    width: '100%',
    textAlign: 'left',
    padding: 'var(--space-3) var(--space-4)',
    marginBottom: 'var(--space-1)',
    background: 'transparent',
    border: '1px solid transparent',
    borderRadius: 'var(--radius-md)',
    cursor: 'pointer',
    color: 'var(--chat-text, #e4e8ef)',
    fontFamily: 'var(--font-body)',
    fontSize: 'var(--text-sm)',
    lineHeight: 1.4,
    transition: 'background 150ms, border-color 150ms',
  },
  itemActive: {
    background: 'rgba(30, 136, 229, 0.15)',
    borderColor: 'var(--accent)',
  },
  itemTitle: {
    fontWeight: 500,
    marginBottom: '2px',
  },
  itemMeta: {
    fontSize: 'var(--text-xs)',
    color: 'var(--chat-muted, #7a8494)',
  },
  newBtn: {
    margin: 'var(--space-3)',
    padding: 'var(--space-3)',
    background: 'var(--accent)',
    color: '#ffffff',
    border: 'none',
    borderRadius: 'var(--radius-md)',
    fontSize: 'var(--text-sm)',
    fontWeight: 600,
    cursor: 'pointer',
    minHeight: '44px',
  },
};

const THREADS = [
  { id: 'general', title: 'General radiation Q&A', meta: 'Safecast CC0 · MCP' },
  { id: 'tokyo', title: 'Tokyo Station area', meta: '847 measurements' },
  { id: 'sensor', title: 'bGeigie-7318 status', meta: 'Live · 0.142 µSv/h' },
  { id: 'chicha', title: 'Chicha safety scheme', meta: '4-bin public scale' },
];

function AssistantsList({ activeId, onSelect, onNewThread }) {
  const [selected, setSelected] = useState(activeId || 'general');

  function handleSelect(id) {
    setSelected(id);
    onSelect?.(id);
  }

  return (
    <aside style={listStyles.rail} aria-label="Assistant threads">
      <div style={listStyles.header}>Threads</div>
      <div style={listStyles.list} role="listbox">
        {THREADS.map((thread) => (
          <button
            key={thread.id}
            type="button"
            role="option"
            aria-selected={selected === thread.id}
            style={{
              ...listStyles.item,
              ...(selected === thread.id ? listStyles.itemActive : {}),
            }}
            onClick={() => handleSelect(thread.id)}
          >
            <div style={listStyles.itemTitle}>{thread.title}</div>
            <div style={listStyles.itemMeta}>{thread.meta}</div>
          </button>
        ))}
      </div>
      <button type="button" style={listStyles.newBtn} onClick={() => onNewThread?.()}>
        New thread
      </button>
    </aside>
  );
}

window.AssistantsList = AssistantsList;
