const { useState } = React;

const bubbleStyles = {
  msg: {
    display: 'flex',
    gap: 'var(--space-3)',
    maxWidth: '100%',
    position: 'relative',
  },
  msgUser: {
    flexDirection: 'row-reverse',
  },
  avatar: {
    width: '30px',
    height: '30px',
    borderRadius: '50%',
    flexShrink: 0,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: '14px',
    overflow: 'hidden',
  },
  avatarUser: {
    background: 'var(--accent)',
    color: '#ffffff',
  },
  avatarBot: {
    background: 'var(--chat-surface, var(--surface))',
    border: '1px solid var(--chat-border, var(--border))',
  },
  avatarImg: {
    width: '100%',
    height: '100%',
    objectFit: 'contain',
  },
  bubble: {
    padding: '10px 14px',
    borderRadius: 'var(--radius-lg)',
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word',
    lineHeight: 1.55,
    fontSize: 'var(--text-base)',
  },
  bubbleUser: {
    background: 'var(--chat-user-bg, var(--accent-muted))',
    border: '1px solid var(--accent)',
    marginLeft: '40px',
    color: 'var(--chat-text, var(--fg))',
  },
  bubbleBot: {
    background: 'var(--chat-surface, var(--surface))',
    border: '1px solid var(--chat-border, var(--border))',
    marginRight: '40px',
    color: 'var(--chat-text, var(--fg))',
    position: 'relative',
  },
  copyBtn: {
    position: 'absolute',
    top: '8px',
    right: '8px',
    background: 'var(--chat-surface, var(--surface))',
    border: '1px solid var(--chat-border, var(--border))',
    borderRadius: '6px',
    padding: '4px 8px',
    fontSize: '11px',
    cursor: 'pointer',
    color: 'var(--chat-muted, var(--muted))',
    opacity: 0,
    transition: 'opacity 150ms, color 150ms, border-color 150ms',
  },
  copyBtnVisible: {
    opacity: 1,
  },
  meta: {
    fontSize: 'var(--text-xs)',
    color: 'var(--chat-muted, var(--muted))',
    marginTop: '4px',
  },
};

function MessageBubble({ role, content, timestamp, botLogoSrc }) {
  const [copied, setCopied] = useState(false);
  const [hover, setHover] = useState(false);
  const isUser = role === 'user';

  function handleCopy() {
    navigator.clipboard.writeText(content).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  }

  return (
    <div
      style={{ ...bubbleStyles.msg, ...(isUser ? bubbleStyles.msgUser : {}) }}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
    >
      <div
        style={{
          ...bubbleStyles.avatar,
          ...(isUser ? bubbleStyles.avatarUser : bubbleStyles.avatarBot),
        }}
        aria-hidden="true"
      >
        {isUser ? (
          'U'
        ) : botLogoSrc ? (
          <img src={botLogoSrc} alt="" style={bubbleStyles.avatarImg} />
        ) : (
          'S'
        )}
      </div>
      <div>
        <div
          style={{
            ...bubbleStyles.bubble,
            ...(isUser ? bubbleStyles.bubbleUser : bubbleStyles.bubbleBot),
          }}
        >
          {content}
          {!isUser && (
            <button
              type="button"
              style={{
                ...bubbleStyles.copyBtn,
                ...((hover || copied) ? bubbleStyles.copyBtnVisible : {}),
                ...(copied ? { color: 'var(--accent)', borderColor: 'var(--accent)' } : {}),
              }}
              onClick={handleCopy}
              aria-label="Copy message"
            >
              {copied ? 'Copied' : 'Copy'}
            </button>
          )}
        </div>
        {timestamp && <div style={bubbleStyles.meta}>{timestamp}</div>}
      </div>
    </div>
  );
}

window.MessageBubble = MessageBubble;
