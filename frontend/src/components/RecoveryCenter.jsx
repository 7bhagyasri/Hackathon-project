import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Save,
  Send,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { dispatchRecoveryAction, fetchSessionDetail, fetchSystemStatus, updateRecoveryAction } from '../api';
import { formatCategory, priorityForScore } from '../constants';
import { formatCurrency, maskEmail } from '../utils/formatters';

export default function RecoveryCenter({
  sessions,
  selectedSessionId,
  onSelectSession,
  onActionSaved,
}) {
  const [priorityFilter, setPriorityFilter] = useState('');
  const [recovery, setRecovery] = useState(null);
  const [evidenceSummary, setEvidenceSummary] = useState('');
  const [subject, setSubject] = useState('');
  const [draft, setDraft] = useState('');
  const [nextAction, setNextAction] = useState('');
  const [deliveryChannel, setDeliveryChannel] = useState('email');
  const [consentVerified, setConsentVerified] = useState(false);
  const [recipientOverride, setRecipientOverride] = useState('');
  const [providerStatus, setProviderStatus] = useState({ email: false, sms: false });
  const [status, setStatus] = useState('draft');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [feedbackMsg, setFeedbackMsg] = useState('');
  const [error, setError] = useState('');
  const [confirmDismissOpen, setConfirmDismissOpen] = useState(false);

  const actionableSessions = [...sessions]
    .filter((s) => {
      if (s.primary_friction === 'none' || !s.primary_friction) return false;
      const prio = priorityForScore(s.risk_score);
      if (priorityFilter && prio !== priorityFilter) return false;
      return true;
    })
    .sort((a, b) => (b.risk_score || 0) - (a.risk_score || 0) || (b.cart_value || 0) - (a.cart_value || 0));

  const targetSessionId = selectedSessionId || (actionableSessions[0]?.id ?? null);

  useEffect(() => {
    fetchSystemStatus()
      .then((sys) => {
        setProviderStatus({
          email: Boolean(sys?.config?.external_email_dispatch_enabled),
          sms: Boolean(sys?.config?.external_sms_dispatch_enabled),
        });
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!targetSessionId) {
      setRecovery(null);
      setEvidenceSummary('');
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError('');
    setFeedbackMsg('');
    fetchSessionDetail(targetSessionId)
      .then((data) => {
        if (cancelled) return;
        const rec = data.recovery;
        setRecovery(rec);
        setEvidenceSummary(data?.friction?.explanation || data?.friction?.likely_root_cause || '');
        if (rec) {
          setSubject(rec.message_subject);
          setDraft(rec.message_draft);
          setNextAction(rec.suggested_next_action);
          setDeliveryChannel(rec.delivery_channel || 'email');
          setConsentVerified(Boolean(rec.customer_consent_verified));
          setStatus(rec.status);
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Failed to load recovery draft.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [targetSessionId]);

  const executeSave = async (overrideStatus) => {
    if (!recovery) return;
    setSaving(true);
    setError('');
    setFeedbackMsg('');
    try {
      const nextStatus = overrideStatus || status;
      const updated = await updateRecoveryAction(recovery.id, {
        message_subject: subject,
        message_draft: draft,
        suggested_next_action: nextAction,
        delivery_channel: deliveryChannel,
        customer_consent_verified: consentVerified,
        status: nextStatus,
      });
      setRecovery(updated);
      setDeliveryChannel(updated.delivery_channel || 'email');
      setConsentVerified(Boolean(updated.customer_consent_verified));
      setStatus(updated.status);
      const sentNote =
        updated.status === 'sent'
          ? ' (locally saved workflow status only — no external email/SMS was sent)'
          : '';
      setFeedbackMsg(`Saved to SQLite with audit log (status: ${updated.status})${sentNote}.`);
      if (onActionSaved) onActionSaved();
    } catch (err) {
      setError(err.message || 'Failed to save recovery action.');
    } finally {
      setSaving(false);
      setConfirmDismissOpen(false);
    }
  };

  const handleDispatch = async () => {
    if (!recovery) return;
    setSaving(true);
    setError('');
    setFeedbackMsg('');
    try {
      const res = await dispatchRecoveryAction(recovery.id, {
        recipient_override: recipientOverride.trim() || null,
      });
      setStatus(res.status);
      setRecovery((prev) => (prev ? { ...prev, status: res.status } : prev));
      setFeedbackMsg(
        `${res.message} Provider receipt: ${res.provider_message_id} (logged to audit trail).`
      );
      if (onActionSaved) onActionSaved();
    } catch (err) {
      setError(err.message || 'External dispatch failed.');
    } finally {
      setSaving(false);
    }
  };

  const handleSaveClick = (overrideStatus) => {
    const desiredStatus = overrideStatus || status;
    if (desiredStatus === 'dismissed' && recovery?.status !== 'dismissed') {
      setConfirmDismissOpen(true);
      return;
    }
    executeSave(overrideStatus);
  };

  if (actionableSessions.length === 0) {
    return (
      <div className="empty-state">
        <Sparkles size={36} color="#64748b" />
        <h3>No Recovery Recommendations Pending</h3>
        <p>
          Upload data or load the synthetic demo and click <strong>Run Analysis</strong> to generate
          prioritized, human-reviewed recovery drafts.
        </p>
      </div>
    );
  }

  return (
    <div>
      <div className="banner banner-info">
        <div>
          <strong>Human-in-the-Loop Safeguard:</strong> All outreach drafts require human review and
          approval. No email or SMS is sent automatically. The <code>sent</code> workflow status is
          recorded locally in SQLite only — no external ESP/CRM dispatch is connected.
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="filters-row">
          <select
            aria-label="Filter recovery queue by priority"
            className="select"
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
          >
            <option value="">All Priority Levels</option>
            <option value="high">High Priority (Indicator ≥ 60)</option>
            <option value="medium">Medium Priority (Indicator 30–59)</option>
            <option value="low">Low Priority (Indicator &lt; 30)</option>
          </select>
          <span style={{ fontSize: '0.82rem', color: '#475569' }}>
            {actionableSessions.length} session(s) prioritized by Risk Indicator &amp; est. cart value
          </span>
        </div>
      </div>

      <div className="split-grid">
        <div className="card" style={{ padding: 0 }}>
          <div style={{ padding: '13px 16px', borderBottom: '1px solid #e2e8f0', fontWeight: 700, fontSize: '0.9rem' }}>
            Recovery Queue ({actionableSessions.length})
          </div>
          <div className="table-wrap" style={{ maxHeight: 600, overflowY: 'auto' }}>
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
                  const active = targetSessionId === s.id || targetSessionId === s.session_key;
                  return (
                    <tr
                      key={s.id}
                      className={`clickable ${active ? 'selected-row' : ''}`}
                      onClick={() => onSelectSession(s.id)}
                      tabIndex={0}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          onSelectSession(s.id);
                        }
                      }}
                    >
                      <td>
                        <div style={{ fontWeight: 600 }}>{s.session_key}</div>
                        <div style={{ fontSize: '0.73rem', color: '#64748b' }}>
                          <code>{s.customer_id}</code> · Risk {s.risk_score ?? 0}
                        </div>
                      </td>
                      <td>{formatCategory(s.primary_friction)}</td>
                      <td>{formatCurrency(s.cart_value)}</td>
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
          {loading && (
            <div style={{ padding: 12 }}>
              <div className="skeleton" style={{ height: 24, width: '60%', marginBottom: 12 }} />
              <div className="skeleton" style={{ height: 180 }} />
            </div>
          )}
          {error && (
            <div className="banner banner-error" role="alert">
              <span><strong>Error:</strong> {error}</span>
            </div>
          )}
          {feedbackMsg && (
            <div className="banner banner-success" role="status">
              <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <CheckCircle2 size={16} /> {feedbackMsg}
              </span>
            </div>
          )}

          {!loading && !error && !recovery && (
            <div style={{ padding: 28, textAlign: 'center', color: '#64748b', fontSize: '0.86rem' }}>
              No recovery draft exists for the selected session yet. Select a session from the
              queue on the left or click <strong>Run Analysis</strong>.
            </div>
          )}

          {recovery && !loading && (
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, marginBottom: 12 }}>
                <div>
                  <h3 style={{ margin: 0, fontSize: '1rem' }}>{recovery.intervention_type}</h3>
                  <div style={{ fontSize: '0.8rem', color: '#475569', marginTop: 2 }}>
                    {recovery.session_key} · Ref: <code>{recovery.customer_id}</code>
                    {recovery.customer_email ? ` (${maskEmail(recovery.customer_email)})` : ''} ·{' '}
                    {formatCategory(recovery.friction_category)}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
                  <span className={`badge badge-${recovery.priority}`}>Priority: {recovery.priority}</span>
                  <span className="badge badge-info">
                    Incentive Cost (Est.): {formatCurrency(recovery.estimated_incentive_cost)}
                  </span>
                  <span className="badge badge-low">
                    <ShieldCheck size={12} /> Net Margin Protected (Est.):{' '}
                    {formatCurrency(recovery.estimated_net_margin_protected)}
                  </span>
                </div>
              </div>

              {evidenceSummary && (
                <div
                  style={{
                    marginBottom: 12,
                    padding: '9px 11px',
                    background: '#f8fafc',
                    border: '1px solid #e2e8f0',
                    borderRadius: 8,
                    fontSize: '0.8rem',
                    color: '#334155',
                  }}
                >
                  <strong style={{ color: '#0f172a' }}>Evidence Summary:</strong> {evidenceSummary}
                </div>
              )}

              {recovery.recommended_alternatives && recovery.recommended_alternatives.length > 0 && (
                <div style={{ marginBottom: 12, padding: 10, background: '#f0f9ff', borderRadius: 8, border: '1px solid #bae6fd' }}>
                  <div style={{ fontSize: '0.76rem', fontWeight: 700, color: '#0369a1', marginBottom: 5 }}>
                    Matched Alternative Products (No Blanket Discount)
                  </div>
                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    {recovery.recommended_alternatives.map((alt, i) => (
                      <span key={`${alt}-${i}`} className="badge badge-info">{alt}</span>
                    ))}
                  </div>
                </div>
              )}

              <div style={{ marginBottom: 12 }}>
                <label className="form-label" htmlFor="recovery-next-action">
                  Suggested Next Business Action
                </label>
                <textarea
                  id="recovery-next-action"
                  className="textarea"
                  rows={2}
                  value={nextAction}
                  onChange={(e) => setNextAction(e.target.value)}
                />
              </div>

              <div style={{ marginBottom: 12 }}>
                <label className="form-label" htmlFor="recovery-subject">
                  Message Subject (Editable Draft)
                </label>
                <input
                  id="recovery-subject"
                  className="input"
                  style={{ width: '100%' }}
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                />
              </div>

              <div style={{ marginBottom: 14 }}>
                <label className="form-label" htmlFor="recovery-draft">
                  Message Body (Human Review Required Before Any Future Dispatch)
                </label>
                <textarea
                  id="recovery-draft"
                  className="textarea"
                  rows={7}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12, marginBottom: 14, padding: 10, background: '#f8fafc', borderRadius: 8, border: '1px solid #e2e8f0' }}>
                <div>
                  <label className="form-label" htmlFor="recovery-channel">
                    Intended Channel (Local Draft Only)
                  </label>
                  <select
                    id="recovery-channel"
                    className="select"
                    style={{ width: '100%' }}
                    value={deliveryChannel}
                    onChange={(e) => setDeliveryChannel(e.target.value)}
                  >
                    <option value="email">Email Draft</option>
                    <option value="sms">SMS Draft</option>
                    <option value="whatsapp_draft">WhatsApp Draft</option>
                    <option value="in_app">In-App Message</option>
                  </select>
                </div>
                <div>
                  <label className="form-label" htmlFor="recovery-recipient">
                    Recipient Override (Email / E.164 Phone for Provider Dispatch)
                  </label>
                  <input
                    id="recovery-recipient"
                    className="input"
                    style={{ width: '100%' }}
                    placeholder="Optional email or +1... phone"
                    value={recipientOverride}
                    onChange={(e) => setRecipientOverride(e.target.value)}
                  />
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, paddingTop: 18 }}>
                  <input
                    id="recovery-consent"
                    type="checkbox"
                    checked={consentVerified}
                    onChange={(e) => setConsentVerified(e.target.checked)}
                  />
                  <label htmlFor="recovery-consent" style={{ fontSize: '0.8rem', fontWeight: 600, color: '#0f172a', cursor: 'pointer' }}>
                    Customer consent &amp; suppression verified (required before marking Sent)
                  </label>
                </div>
              </div>

              <div style={{ fontSize: '0.76rem', color: '#475569', marginBottom: 12 }}>
                Provider Status: SMTP Email ={' '}
                <strong>{providerStatus.email ? 'Configured' : 'Not Configured'}</strong> · Twilio SMS ={' '}
                <strong>{providerStatus.sms ? 'Configured' : 'Not Configured'}</strong>
              </div>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <label className="form-label" htmlFor="recovery-status" style={{ margin: 0 }}>
                    Local Workflow Status:
                  </label>
                  <select
                    id="recovery-status"
                    className="select"
                    value={status}
                    onChange={(e) => setStatus(e.target.value)}
                  >
                    <option value="draft">Draft</option>
                    <option value="approved">Approved</option>
                    <option value="sent">Sent (local status only)</option>
                    <option value="dismissed">Dismissed</option>
                  </select>
                </div>

                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <button
                    className="btn btn-outline"
                    disabled={saving}
                    onClick={() => handleSaveClick()}
                  >
                    <Save size={14} /> {saving ? 'Saving...' : 'Save Changes'}
                  </button>
                  <button
                    className="btn btn-primary"
                    disabled={saving}
                    onClick={() => handleSaveClick('approved')}
                  >
                    <Send size={14} /> Approve Draft
                  </button>
                  <button
                    className="btn btn-navy"
                    disabled={saving}
                    title="Requires approved status, verified consent, clean suppression check, and SMTP/Twilio env config"
                    onClick={handleDispatch}
                  >
                    <Send size={14} /> Dispatch via Provider
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {confirmDismissOpen && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="dismiss-title">
          <div className="modal-card">
            <h3 id="dismiss-title" style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
              <AlertTriangle size={18} color="#d97706" /> Confirm Dismissal
            </h3>
            <p style={{ fontSize: '0.86rem', color: '#475569' }}>
              Mark recovery action for <strong>{recovery?.session_key}</strong> as{' '}
              <code>dismissed</code>? This action is recorded in the local audit trail.
            </p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 16 }}>
              <button
                className="btn btn-outline"
                disabled={saving}
                onClick={() => setConfirmDismissOpen(false)}
              >
                Cancel
              </button>
              <button
                className="btn btn-danger-outline"
                disabled={saving}
                onClick={() => executeSave('dismissed')}
              >
                {saving ? 'Updating...' : 'Confirm Dismiss'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
