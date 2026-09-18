const { useState, useRef, useEffect } = React;
const { MessageBubble, InputBar, AssistantsList } = window;

const chatAreaStyles = {
  shell: {
    display: 'flex',
    flexDirection: 'row',
    height: '100%',
    background: 'var(--chat-bg, #1a1e24)',
    color: 'var(--chat-text, #e4e8ef)',
  },
  main: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    minWidth: 0,
  },
  header: {
    display: 'flex',
    alignItems: 'center',
    gap: 'var(--space-3)',
    padding: 'var(--space-4) var(--space-5)',
    borderBottom: '1px solid var(--chat-border, #2e3540)',
    flexShrink: 0,
  },
  logo: {
    width: '32px',
    height: '32px',
    borderRadius: 'var(--radius-md)',
    objectFit: 'contain',
  },
  title: {
    fontSize: 'var(--text-md)',
    fontWeight: 600,
    color: 'var(--chat-text, #e4e8ef)',
  },
  subtitle: {
    fontSize: 'var(--text-xs)',
    color: 'var(--chat-muted, #7a8494)',
  },
  messages: {
    flex: 1,
    overflowY: 'auto',
    padding: 'var(--space-5)',
    display: 'flex',
    flexDirection: 'column',
    gap: 'var(--space-4)',
  },
  empty: {
    textAlign: 'center',
    color: 'var(--chat-muted, #7a8494)',
    padding: 'var(--space-12) var(--space-6)',
    fontSize: 'var(--text-base)',
    lineHeight: 1.6,
  },
  typing: {
    fontSize: 'var(--text-sm)',
    color: 'var(--chat-muted, #7a8494)',
    fontStyle: 'italic',
    padding: '0 var(--space-5)',
  },
};

const SEED_MESSAGES = [
  {
    id: 'welcome',
    role: 'bot',
    content: 'Safecast Radiation Assistant — ask about dose rates, sensors, or measurements in an area. All data is CC0 from Safecast volunteers.',
    timestamp: 'System',
  },
];

const SAMPLE_REPLIES = [
  'Background dose near Tokyo Station averages 0.09 µSv/h from 1,247 Safecast measurements in the last 30 days. Source: Safecast CC0.',
  'bGeigie-7318 is live — last reading 0.142 µSv/h captured 2 minutes ago at 35.6812°N, 139.7671°E.',
  'The Chicha safety scheme uses four bins: green (0–11 µR/h), yellow (11–30), red (30–100), black (>100). Always label units.',
];

function ChatArea({ logoSrc }) {
  const [messages, setMessages] = useState(SEED_MESSAGES);
  const [typing, setTyping] = useState(false);
  const messagesRef = useRef(null);

  useEffect(() => {
    const el = messagesRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, typing]);

  function handleSend(text) {
    const userMsg = {
      id: 'u-' + Date.now(),
      role: 'user',
      content: text,
      timestamp: 'Just now',
    };
    setMessages((prev) => [...prev, userMsg]);
    setTyping(true);

    setTimeout(() => {
      const reply = SAMPLE_REPLIES[Math.floor(Math.random() * SAMPLE_REPLIES.length)];
      setMessages((prev) => [
        ...prev,
        {
          id: 'b-' + Date.now(),
          role: 'bot',
          content: reply,
          timestamp: 'Safecast assistant',
        },
      ]);
      setTyping(false);
    }, 900);
  }

  return (
    <div style={chatAreaStyles.shell} data-surface="radiation-assistant">
      <AssistantsList activeId="general" onNewThread={() => handleSend('New measurement query')} />
      <div style={chatAreaStyles.main}>
      <header style={chatAreaStyles.header}>
        <img
          src={logoSrc || '../../build/favicon-32x32.png'}
          alt=""
          style={chatAreaStyles.logo}
        />
        <div>
          <div style={chatAreaStyles.title}>Radiation Assistant</div>
          <div style={chatAreaStyles.subtitle}>
            MCP-powered · Safecast CC0 data
          </div>
        </div>
      </header>

      <div ref={messagesRef} style={chatAreaStyles.messages} role="log" aria-live="polite">
        {messages.length === 1 && (
          <div style={chatAreaStyles.empty}>
            Try: &ldquo;What is the dose rate near Fukushima?&rdquo; or &ldquo;Which sensors are live?&rdquo;
          </div>
        )}
        {messages.map((msg) => (
          <MessageBubble
            key={msg.id}
            role={msg.role}
            content={msg.content}
            timestamp={msg.timestamp}
            botLogoSrc={logoSrc || '../../build/favicon-32x32.png'}
          />
        ))}
        {typing && <div style={chatAreaStyles.typing}>Checking Safecast data…</div>}
      </div>

      <InputBar onSend={handleSend} disabled={typing} />
      </div>
    </div>
  );
}

window.ChatArea = ChatArea;
