import React, { useEffect, useState } from 'react';
import { Send, Save, CheckCircle2, Sparkles, ShieldCheck } from 'lucide-react';
import { fetchSessionDetail, updateRecoveryAction } from '../api';
import { formatCategory, priorityForScore } from '../constants';

export default function RecoveryCenter({
  sessions,
  selectedSessionId,
  onSelectSession,
  onActionSaved,
}) {
  const [priorityFilter, setPriorityFilter] = useState('');
  const [recovery, setRecovery] = useState(null);
  const [subject, setSubject] = useState('');
  const [draft, setDraft] = useState('');
  const [nextAction, setNextAction] = useState('');
  const [status, setStatus] = useState('draft');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [feedbackMsg, setFeedbackMsg] = useState('');
  const [error, setError] = useState('');

  const actionableSessions = sessions.filter((s) => {
    if (s.primary_friction === 'none' || !s.primary_friction) return false;
    const prio = priorityForScore(s.risk_score);
    if (priorityFilter && prio !== priorityFilter) return false;
    return true;
  });

  useEffect(() => {
    const targetId = selectedSessionId || (actionableSessions[0]?.id ?? null);
    if (!targetId) {
      setRecovery(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError('');
    setFeedbackMsg('');
    fetchSessionDetail(targetId)
      .then((data) => {
        if (cancelled) return;
        const rec = data.recovery;
        setRecovery(rec);
        if (rec) {
          setSubject(rec.message_subject);
          setDraft(rec.message_draft);
          setNextAction(rec.suggested_next_action);
          setStatus(rec.status);
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedSessionId, sessions.length]);

  const handleSave = async (overrideStatus) => {
    if (!recovery) return;
    setSaving(true);
    setError('');
    setFeedbackMsg('');
    try {
      const updated = await updateRecoveryAction(recovery.id, {
        message_subject: subject,
        message_draft: draft,
        suggested_next_action: nextAction,
        status: overrideStatus || status,
      });
      setRecovery(updated);
      setStatus(updated.status);
      setFeedbackMsg(`Saved changes to SQLite (status: ${updated.status}).`);
      if (onActionSaved) onActionSaved();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  if (actionableSessions.length === 0) {
    return (
      <div className="empty-state">
        <Sparkles size={36} color="#64748b" />
        <h3>No Recovery Recommendations Pending</h3>
        <p>
          Upload data, load the synthetic demo, and run analysis to generate prioritized recovery
          interventions and personalized outreach drafts.
        </p>
      </div>
    );
  }

  return (
    <div>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="filters-row" style={{ marginBottom: 0 }}>
          <select
            className="select"
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
          >
            <option value="">All Priority Levels</option>
            <option value="high">High Priority (Risk ≥ 60)</option>
            <option value="medium">Medium Priority (Risk 30–59)</option>
            <option value="low">Low Priority (Risk &lt; 30)</option>
          </select>
          <div style={{ alignSelf: 'center', fontSize: '0.84rem', color: '#475569' }}>
            {actionableSessions.length} session(s) with margin-aware recovery actions (template-driven, no external LLM required)
          </div>
        </div>
      </div>

      <div className="split-grid">
        <div className="card" style={{ padding: 0 }}>
          <div style={{ padding: '14px 16px', borderBottom: '1px solid #e2e8f0', fontWeight: 700 }}>
            Recovery Queue ({actionableSessions.length})
          </div>
          <div className="table-wrap" style={{ maxHeight: 580, overflowY: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Session</th>
                  <th>Friction</th>
                  <th>Cart</th>
                  <th>Priority</th>
                </tr>
              </thead>
              <tbody>
                {actionableSessions.map((s) => {
                  const prio = priorityForScore(s.risk_score);
                  const active = (selectedSessionId || actionableSessions[0]?.id) === s.id;
                  return (
                    <tr
                      key={s.id}
                      className={`clickable ${active ? 'selected-row' : ''}`}
                      onClick={() => onSelectSession(s.id)}
                    >
                      <td>
                        <div style={{ fontWeight: 600 }}>{s.session_key}</div>
                        <div style={{ fontSize: '0.76rem', color: '#64748b' }}>
                          {s.customer_name || s.customer_id}
                        </div>
                      </td>
                      <td>{formatCategory(s.primary_friction)}</td>
                      <td>${s.cart_value.toFixed(2)}</td>
                      <td>
                        <span className={`badge badge-${prio}`}>{prio}</span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          {loading && <div>Loading recovery draft...</div>}
          {error && <div className="banner banner-error">{error}</div>}
          {feedbackMsg && (
            <div className="banner banner-success">
              <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <CheckCircle2 size={16} /> {feedbackMsg}
              </span>
            </div>
          )}

          {recovery && !loading && (
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 14 }}>
                <div>
                  <h3 style={{ margin: 0 }}>{recovery.intervention_type}</h3>
                  <div style={{ fontSize: '0.84rem', color: '#475569' }}>
                    {recovery.session_key} · {recovery.customer_name || recovery.customer_id}{' '}
                    {recovery.customer_email ? `(${recovery.customer_email})` : ''} · Cart $
                    {recovery.cart_value.toFixed(2)}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                  <span className={`badge badge-${recovery.priority}`}>
                    Priority: {recovery.priority}
                  </span>
                  <span className="badge badge-low">
                    <ShieldCheck size={12} /> Net Margin Protected: ${(recovery.estimated_net_margin_protected || 0).toFixed(2)}
                  </span>
                  <span className="badge badge-info">
                    Incentive Cost: ${(recovery.estimated_incentive_cost || 0).toFixed(2)}
                  </span>
                </div>
              </div>

              {recovery.recommended_alternatives && recovery.recommended_alternatives.length > 0 && (
                <div style={{ marginBottom: 12, padding: 10, background: '#f8fafc', borderRadius: 8, border: '1px solid #e2e8f0' }}>
                  <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#475569', marginBottom: 6 }}>
                    Matched Alternative Products (0% Margin Giveaway)
                  </div>
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    {recovery.recommended_alternatives.map((alt, i) => (
                      <span key={i} className="badge badge-synthetic">{alt}</span>
                    ))}
                  </div>
                </div>
              )}

              <div style={{ marginBottom: 14 }}>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 700, marginBottom: 5 }}>
                  Suggested Next Business Action
                </label>
                <textarea
                  className="textarea"
                  rows={2}
                  value={nextAction}
                  onChange={(e) => setNextAction(e.target.value)}
                />
              </div>

              <div style={{ marginBottom: 14 }}>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 700, marginBottom: 5 }}>
                  Editable Message Subject
                </label>
                <input
                  className="input"
                  style={{ width: '100%' }}
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                />
              </div>

              <div style={{ marginBottom: 14 }}>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 700, marginBottom: 5 }}>
                  Personalized Recovery Message Draft
                </label>
                <textarea
                  className="textarea"
                  rows={8}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                />
              </div>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <label style={{ fontSize: '0.82rem', fontWeight: 600 }}>Workflow Status:</label>
                  <select
                    className="select"
                    value={status}
                    onChange={(e) => setStatus(e.target.value)}
                  >
                    <option value="draft">Draft</option>
                    <option value="approved">Approved</option>
                    <option value="sent">Marked Sent</option>
                    <option value="dismissed">Dismissed</option>
                  </select>
                </div>

                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    className="btn btn-outline"
                    disabled={saving}
                    onClick={() => handleSave()}
                  >
                    <Save size={15} /> {saving ? 'Saving...' : 'Save Draft'}
                  </button>
                  <button
                    className="btn btn-primary"
                    disabled={saving}
                    onClick={() => handleSave('approved')}
                  >
                    <Send size={15} /> Approve Recovery Action
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
