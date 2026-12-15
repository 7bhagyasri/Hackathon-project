import React, { useState } from 'react';
import { ShieldAlert, ArrowRight, MessageSquareText, Layers, GitBranch, Zap } from 'lucide-react';
import { formatCategory } from '../constants';

export default function FrictionIntelligence({
  findings,
  onJumpToRecovery,
  onInspectSession,
}) {
  const [categoryFilter, setCategoryFilter] = useState('');
  const [riskFilter, setRiskFilter] = useState('');

  const filtered = findings.filter((f) => {
    if (categoryFilter && f.primary_category !== categoryFilter) return false;
    if (riskFilter && f.risk_level !== riskFilter) return false;
    return true;
  });

  if (findings.length === 0) {
    return (
      <div className="empty-state">
        <ShieldAlert size={36} color="#64748b" />
        <h3>No Friction Findings Available</h3>
        <p>
          Upload journey data (or load the synthetic demo) and click <strong>Run Analysis</strong> to
          generate explainable friction findings and risk indicators.
        </p>
      </div>
    );
  }

  return (
    <div>
      <div className="banner banner-info">
        <div>
          <strong>Explainable Scoring Notice:</strong> Scores are transparent{' '}
          <strong>0–100 Friction Risk Indicators</strong> (weighted heuristic across outcome,
          payment gate, hesitation, and cart value—never double-counting correlated retries). They
          are not calibrated conversion probabilities.
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="filters-row" style={{ marginBottom: 0 }}>
          <select
            className="select"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
          >
            <option value="">All Friction Categories</option>
            <option value="payment_friction">Payment Friction</option>
            <option value="delivery_uncertainty">Delivery Uncertainty</option>
            <option value="poor_recommendation">Poor Recommendations</option>
            <option value="product_uncertainty">Product Uncertainty</option>
            <option value="checkout_abandonment">Checkout Abandonment</option>
          </select>
          <select
            className="select"
            value={riskFilter}
            onChange={(e) => setRiskFilter(e.target.value)}
          >
            <option value="">All Risk Levels</option>
            <option value="critical">Critical (80–100)</option>
            <option value="high">High (60–79)</option>
            <option value="medium">Medium (30–59)</option>
            <option value="low">Low (0–29)</option>
          </select>
          <div style={{ alignSelf: 'center', fontSize: '0.84rem', color: '#475569' }}>
            Showing {filtered.length} of {findings.length} friction findings
          </div>
        </div>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
        {filtered.map((item) => {
          const earliestTrigger = (item.prefix_trajectory || []).find(
            (p) => Boolean(p.in_session_trigger) && p.step_index < (item.prefix_trajectory || []).length
          );
          return (
            <div key={item.id} className="card">
              <div
                style={{
                  display: 'flex',
                  flexWrap: 'wrap',
                  justifyContent: 'space-between',
                  gap: 12,
                  borderBottom: '1px solid #e2e8f0',
                  paddingBottom: 12,
                  marginBottom: 12,
                }}
              >
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    <strong style={{ fontSize: '1rem' }}>{item.session_key}</strong>
                    <span className={`badge badge-${item.risk_level}`}>
                      Risk Indicator: {item.risk_score}/100 ({item.risk_level})
                    </span>
                    <span className="badge badge-info">
                      {formatCategory(item.primary_category)}
                    </span>
                    {item.is_synthetic && <span className="badge badge-synthetic">Synthetic</span>}
                  </div>
                  <div style={{ fontSize: '0.83rem', color: '#475569', marginTop: 4 }}>
                    Customer: {item.customer_name || item.customer_id} · Peak Cart: $
                    {item.cart_value.toFixed(2)} · Status: {item.purchase_status}
                  </div>
                </div>

                <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                  <button
                    className="btn btn-outline"
                    onClick={() => onInspectSession(item.session_id)}
                  >
                    Timeline &amp; Prefix Playback
                  </button>
                  <button
                    className="btn btn-primary"
                    onClick={() => onJumpToRecovery(item.session_id)}
                  >
                    Recovery Action <ArrowRight size={14} />
                  </button>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 16 }}>
                <div>
                  <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#475569', textTransform: 'uppercase' }}>
                    Primary Root Cause
                  </div>
                  <p style={{ margin: '4px 0 10px', fontWeight: 600 }}>{item.likely_root_cause}</p>

                  {item.causal_hypotheses && item.causal_hypotheses.length > 0 && (
                    <div style={{ marginBottom: 12 }}>
                      <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#475569', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: 5 }}>
                        <GitBranch size={13} /> Ranked Multi-Cause Hypotheses
                      </div>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 6 }}>
                        {item.causal_hypotheses.map((hyp) => (
                          <div
                            key={hyp.rank}
                            style={{
                              padding: '7px 10px',
                              background: '#f8fafc',
                              border: '1px solid #e2e8f0',
                              borderRadius: 8,
                              fontSize: '0.82rem',
                            }}
                          >
                            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                              <strong>#{hyp.rank} {formatCategory(hyp.category)}</strong>
                              <span className="badge badge-info">{hyp.confidence_share_pct}% signal share</span>
                            </div>
                            <div style={{ color: '#334155', marginTop: 2 }}>{hyp.cause}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {earliestTrigger && (
                    <div
                      style={{
                        padding: '8px 10px',
                        background: '#ecfdf5',
                        border: '1px solid #a7f3d0',
                        borderRadius: 8,
                        fontSize: '0.81rem',
                        marginBottom: 10,
                        color: '#065f46',
                      }}
                    >
                      <Zap size={13} style={{ verticalAlign: 'middle' }} />{' '}
                      <strong>Pre-Exit Prediction (Step {earliestTrigger.step_index}):</strong>{' '}
                      Risk reached <strong>{earliestTrigger.risk_score}/100</strong> before exit →{' '}
                      {earliestTrigger.in_session_trigger}
                    </div>
                  )}

                  <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#475569', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: 5 }}>
                    <Layers size={13} /> Transparent Score Breakdown
                  </div>
                  <ul style={{ margin: '6px 0 0', paddingLeft: 18, fontSize: '0.83rem' }}>
                    {item.score_breakdown.map((sb, i) => (
                      <li key={i}>
                        <strong>+{sb.points} pts</strong> ({sb.factor}): {sb.detail}
                      </li>
                    ))}
                  </ul>
                </div>

                <div>
                  <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#475569', textTransform: 'uppercase' }}>
                    Supporting Event Evidence ({item.evidence.length})
                  </div>
                  {item.evidence.length === 0 ? (
                    <p style={{ fontSize: '0.84rem', color: '#64748b' }}>No specific failure events logged.</p>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 6 }}>
                      {item.evidence.map((ev, i) => (
                        <div
                          key={i}
                          style={{
                            padding: '8px 10px',
                            background: '#f8fafc',
                            border: '1px solid #e2e8f0',
                            borderRadius: 8,
                            fontSize: '0.82rem',
                          }}
                        >
                          <div>
                            <code>{ev.event_uid}</code> · <strong>{ev.event_type}</strong>{' '}
                            <span style={{ color: '#64748b' }}>({ev.page})</span>
                          </div>
                          <div style={{ color: '#334155', marginTop: 2 }}>{ev.detail}</div>
                        </div>
                      ))}
                    </div>
                  )}

                  {item.feedback_items && item.feedback_items.length > 0 && (
                    <div style={{ marginTop: 12 }}>
                      <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#475569', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: 5 }}>
                        <MessageSquareText size={13} /> NLP Feedback Classification (Demo Model)
                      </div>
                      {item.feedback_items.map((fb) => (
                        <div
                          key={fb.id}
                          style={{
                            marginTop: 6,
                            padding: 10,
                            background: '#eef2ff',
                            borderRadius: 8,
                            fontSize: '0.82rem',
                          }}
                        >
                          <div>"{fb.feedback_text}"</div>
                          <div style={{ marginTop: 4, display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                            <span className={`badge ${fb.is_ambiguous ? 'badge-medium' : 'badge-info'}`}>
                              Theme: {fb.predicted_theme} ({Math.round(fb.confidence * 100)}%)
                            </span>
                            <span style={{ fontSize: '0.75rem', color: '#475569' }}>
                              {fb.model_disclosure}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
