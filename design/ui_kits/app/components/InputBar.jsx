const { useState, useRef } = React;

const inputBarStyles = {
  bar: {
    display: 'flex',
    gap: 'var(--space-3)',
    padding: 'var(--space-4) var(--space-5)',
    borderTop: '1px solid var(--chat-border, var(--border))',
    background: 'var(--chat-bg, var(--surface))',
    flexShrink: 0,
  },
  textarea: {
    flex: 1,
    padding: '12px 16px',
    fontFamily: 'var(--font-body)',
    fontSize: 'var(--text-base)',
    lineHeight: 1.5,
    color: 'var(--chat-text, var(--fg))',
    background: 'var(--chat-surface, var(--surface-2))',
    border: '1px solid var(--chat-border, var(--border))',
    borderRadius: 'var(--radius-lg)',
    resize: 'none',
    minHeight: '44px',
    maxHeight: '120px',
    outline: 'none',
  },
  textareaFocus: {
    borderColor: 'var(--accent)',
    boxShadow: '0 0 0 3px var(--accent-muted)',
  },
  sendBtn: {
    alignSelf: 'flex-end',
    padding: '10px 20px',
    minHeight: '44px',
    background: 'var(--action)',
    color: '#ffffff',
    border: 'none',
    borderRadius: 'var(--radius-md)',
    fontFamily: 'var(--font-body)',
    fontSize: 'var(--text-base)',
    fontWeight: 600,
    cursor: 'pointer',
    transition: 'background 150ms',
  },
  sendBtnDisabled: {
    opacity: 0.4,
    cursor: 'default',
  },
  hint: {
    fontSize: 'var(--text-xs)',
    color: 'var(--chat-muted, var(--muted))',
    padding: '0 var(--space-5) var(--space-3)',
    background: 'var(--chat-bg, var(--surface))',
  },
};

function InputBar({ onSend, placeholder, disabled }) {
  const [text, setText] = useState('');
  const [focused, setFocused] = useState(false);
  const textareaRef = useRef(null);

  function handleSubmit(e) {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setText('');
    if (textareaRef.current) textareaRef.current.style.height = 'auto';
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  }

  function handleInput(e) {
    setText(e.target.value);
    e.target.style.height = 'auto';
    e.target.style.height = Math.min(e.target.scrollHeight, 120) + 'px';
  }

  const canSend = text.trim().length > 0 && !disabled;

  return (
    <form onSubmit={handleSubmit}>
      <div style={inputBarStyles.bar}>
        <textarea
          ref={textareaRef}
          value={text}
          onChange={handleInput}
          onKeyDown={handleKeyDown}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          placeholder={placeholder || 'Ask about dose rates, sensors, or an area…'}
          rows={1}
          disabled={disabled}
          style={{
            ...inputBarStyles.textarea,
            ...(focused ? inputBarStyles.textareaFocus : {}),
          }}
          aria-label="Message input"
        />
        <button
          type="submit"
          disabled={!canSend}
          style={{
            ...inputBarStyles.sendBtn,
            ...(!canSend ? inputBarStyles.sendBtnDisabled : {}),
          }}
        >
          Send
        </button>
      </div>
      <div style={inputBarStyles.hint}>
        Plain factual answers only — not health advice. Data from Safecast CC0.
      </div>
    </form>
  );
}

window.InputBar = InputBar;
