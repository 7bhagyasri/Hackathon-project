import React, { useState } from 'react';
import { Bot, Send, Sparkles, User } from 'lucide-react';
import { askCustomerAssistant } from '../api';
import { formatCurrency } from '../utils/formatters';

const QUICK_PROMPTS = [
  'Why did my card fail with CARD_DECLINED_3DS?',
  'When will my order ship and why is shipping fee high?',
  'పేమెంట్ ఫెయిల్ అయింది UPI పనిచేయడం లేదు',
  'Which laptop compatibility or alternative model fits best?',
];

export default function AIAssistant({ sessions = [], selectedSessionId, onJumpToRecovery }) {
  const [contextSessionId, setContextSessionId] = useState(selectedSessionId ? String(selectedSessionId) : '');
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [messages, setMessages] = useState([
    {
      id: 'welcome',
      role: 'assistant',
      text: 'Hello! Ask a payment troubleshooting, delivery/shipping, or product compatibility question (English or Telugu/Tenglish). Optionally attach a persisted session below to ground answers in real observed session facts.',
      facts: [],
      actions: [],
      meta: null,
    },
  ]);

  const handleSend = async (overrideText) => {
    const query = (overrideText ?? input).trim();
    if (!query || busy) return;
    if (!overrideText) setInput('');
    setError('');
    setBusy(true);

    const userMsg = { id: `u-${Date.now()}`, role: 'user', text: query };
    setMessages((prev) => [...prev, userMsg]);

    try {
      const res = await askCustomerAssistant({
        message: query,
        session_id: contextSessionId ? Number(contextSessionId) : null,
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          text: res.reply,
          facts: res.grounded_facts || [],
          actions: res.suggested_actions || [],
          meta: {
            intent: res.intent,
            language: res.language_detected,
            disclosure: res.disclosure,
          },
        },
      ]);
    } catch (err) {
      setError(err.message || 'Assistant request failed.');
    } finally {
      setBusy(false);
    }
  };

  const activeSession = sessions.find((s) => String(s.id) === String(contextSessionId));

  return (
    <div>
      <div className="banner banner-info">
        <div>
          <strong>Grounded Deterministic Assistant:</strong> Responses are constructed strictly from
          observed session attributes and verified support playbooks via{' '}
          <code>POST /api/assistant/respond</code> (English + Telugu/Tenglish). No unverified
          external LLM promises are generated.
        </div>
      </div>

      <div className="split-grid">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title"><Sparkles size={16} color="#0284c7" /> Session Grounding &amp; Prompts</h3>
          </div>

          <div style={{ marginBottom: 14 }}>
            <label className="form-label" htmlFor="assistant-session-select">
              Ground Answers in Session (Optional)
            </label>
            <select
              id="assistant-session-select"
              className="select"
              style={{ width: '100%' }}
              value={contextSessionId}
              onChange={(e) => setContextSessionId(e.target.value)}
            >
              <option value="">General Support Mode (No Session Attached)</option>
              {sessions.slice(0, 120).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.session_key} · {s.purchase_status} · {formatCurrency(s.cart_value)}
                </option>
              ))}
            </select>
          </div>

          {activeSession && (
            <div className="info-tile" style={{ marginBottom: 14 }}>
              <div className="info-tile-label">Attached Session Summary</div>
              <div className="info-tile-value" style={{ fontSize: '0.86rem' }}>
                {activeSession.session_key} ({activeSession.purchase_status})
              </div>
              <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: 4 }}>
                Cart: {formatCurrency(activeSession.cart_value)} · Failures: {activeSession.payment_failures}
              </div>
              {onJumpToRecovery && activeSession.primary_friction && activeSession.primary_friction !== 'none' && (
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  style={{ marginTop: 8 }}
                  onClick={() => onJumpToRecovery(activeSession.id)}
                >
                  Open in Recovery Center
                </button>
              )}
            </div>
          )}

          <div className="form-label">Quick Sample Questions</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q}
                type="button"
                className="btn btn-outline btn-sm"
                style={{ justifyContent: 'flex-start', textAlign: 'left', whiteSpace: 'normal' }}
                disabled={busy}
                onClick={() => handleSend(q)}
              >
                {q}
              </button>
            ))}
          </div>
        </div>

        <div className="card" style={{ display: 'flex', flexDirection: 'column', minHeight: 500 }}>
          <div className="card-header">
            <h3 className="card-title"><Bot size={16} color="#0284c7" /> Support Troubleshooting Console</h3>
          </div>

          {error && (
            <div className="banner banner-error" role="alert">
              <span><strong>Error:</strong> {error}</span>
            </div>
          )}

          <div
            style={{
              flex: 1,
              display: 'flex',
              flexDirection: 'column',
              gap: 10,
              maxHeight: 420,
              overflowY: 'auto',
              padding: '4px 2px 12px',
            }}
          >
            {messages.map((m) => (
              <div
                key={m.id}
                style={{
                  alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
                  maxWidth: '88%',
                  padding: '10px 12px',
                  borderRadius: 10,
                  background: m.role === 'user' ? '#0b1426' : '#f8fafc',
                  color: m.role === 'user' ? '#f8fafc' : '#0f172a',
                  border: m.role === 'user' ? 'none' : '1px solid #e2e8f0',
                  fontSize: '0.84rem',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4, fontSize: '0.73rem', opacity: 0.8 }}>
                  {m.role === 'user' ? <User size={12} /> : <Bot size={12} />}
                  <strong>{m.role === 'user' ? 'Customer / Operator Query' : 'JourneyPulse Assistant'}</strong>
                  {m.meta && (
                    <>
                      <span className="badge badge-info">{m.meta.intent}</span>
                      <span className="badge badge-neutral">lang: {m.meta.language}</span>
                    </>
                  )}
                </div>
                <div style={{ whiteSpace: 'pre-wrap' }}>{m.text}</div>

                {m.facts && m.facts.length > 0 && (
                  <div style={{ marginTop: 8, paddingTop: 6, borderTop: '1px solid #e2e8f0', fontSize: '0.76rem', color: '#475569' }}>
                    <strong>Grounded Session Facts:</strong> {m.facts.join(' · ')}
                  </div>
                )}

                {m.actions && m.actions.length > 0 && (
                  <div style={{ marginTop: 6, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    {m.actions.map((act, i) => (
                      <span key={i} className="badge badge-low">{act}</span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            style={{ display: 'flex', gap: 8, paddingTop: 10, borderTop: '1px solid #e2e8f0' }}
          >
            <input
              aria-label="Ask customer assistant"
              className="input"
              style={{ flex: 1 }}
              placeholder="Ask about a payment failure, delivery ETA, or product compatibility (EN / TE)..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
            <button type="submit" className="btn btn-primary" disabled={busy || !input.trim()}>
              <Send size={14} /> {busy ? 'Sending...' : 'Send'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
