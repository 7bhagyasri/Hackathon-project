import React, { useMemo, useRef, useState } from 'react';
import {
  ArrowRight,
  FlaskConical,
  GitBranch,
  Layers,
  MessageSquareText,
  ShieldAlert,
  Upload,
  Zap,
} from 'lucide-react';
import { evaluateHistoricalPaymentModel, fetchNlpEvaluation } from '../api';
import { formatCategory } from '../constants';
import { formatCurrency, formatDateTime, formatRatioAsPercent } from '../utils/formatters';

const DIMENSION_CAPS = {
  'Outcome & Funnel Stage': 30,
  'Payment Gate Friction': 35,
  'Behavioural Hesitation': 20,
  'Cart Value & Exit/Support Signal': 15,
};

function barColor(level) {
  if (level === 'critical') return '#dc2626';
  if (level === 'high') return '#ea580c';
  if (level === 'medium') return '#d97706';
  return '#059669';
}

export default function FrictionIntelligence({
  findings,
  onJumpToRecovery,
  onInspectSession,
}) {
  const [categoryFilter, setCategoryFilter] = useState('');
  const [riskFilter, setRiskFilter] = useState('');
  const [sortBy, setSortBy] = useState('score_desc');
  const [nlpEval, setNlpEval] = useState(null);
  const [evalLoading, setEvalLoading] = useState(false);
  const [evalError, setEvalError] = useState('');
  const [paymentEval, setPaymentEval] = useState(null);
  const [paymentEvalBusy, setPaymentEvalBusy] = useState(false);
  const [paymentEvalError, setPaymentEvalError] = useState('');
  const histCsvRef = useRef(null);

  const handleHistoricalPaymentEval = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    setPaymentEvalBusy(true);
    setPaymentEvalError('');
    try {
      const data = await evaluateHistoricalPaymentModel(file);
      setPaymentEval(data);
    } catch (err) {
      setPaymentEval(null);
      setPaymentEvalError(err.message || 'Historical payment evaluation failed.');
    } finally {
      setPaymentEvalBusy(false);
    }
  };

  const handleLoadEval = async () => {
    setEvalLoading(true);
    setEvalError('');
    try {
      const data = await fetchNlpEvaluation();
      setNlpEval(data);
    } catch (err) {
      setEvalError(err.message || 'Unable to run NLP fixture evaluation.');
    } finally {
      setEvalLoading(false);
    }
  };

  const filtered = useMemo(() => {
    const base = findings.filter((f) => {
      if (categoryFilter && f.primary_category !== categoryFilter) return false;
      if (riskFilter && f.risk_level !== riskFilter) return false;
      return true;
    });
    return [...base].sort((a, b) => {
      if (sortBy === 'score_asc') return a.risk_score - b.risk_score;
      if (sortBy === 'cart_desc') return (b.cart_value || 0) - (a.cart_value || 0);
      if (sortBy === 'session_asc') return (a.session_key || '').localeCompare(b.session_key || '');
      return b.risk_score - a.risk_score || (b.cart_value || 0) - (a.cart_value || 0);
    });
  }, [findings, categoryFilter, riskFilter, sortBy]);

  if (findings.length === 0) {
    return (
      <div className="empty-state">
        <ShieldAlert size={36} color="#64748b" />
        <h3>No Friction Findings Available</h3>
        <p>
          Upload journey data (or load the synthetic demo) and click <strong>Run Analysis</strong> to
          generate explainable friction findings and heuristic risk indicators.
        </p>
      </div>
    );
  }

  return (
    <div>
      <div className="banner banner-info">
        <div>
          <strong>Heuristic Indicator Disclosure:</strong> Scores below are transparent{' '}
          <strong>0–100 Friction Risk Indicators (heuristic)</strong> summed across 4 capped
          dimensions — Outcome (0–30), Payment Gate (0–35), Pre-Payment Hesitation (0–20), and Cart
          Value &amp; Escalation (0–15). They never double-count repeated retries and are{' '}
          <strong>not abandonment probabilities</strong>.
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="filters-row">
          <select
            aria-label="Filter findings by category"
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
            aria-label="Filter findings by priority or risk level"
            className="select"
            value={riskFilter}
            onChange={(e) => setRiskFilter(e.target.value)}
          >
            <option value="">All Risk Levels / Priorities</option>
            <option value="critical">Critical (80–100)</option>
            <option value="high">High (60–79)</option>
            <option value="medium">Medium (30–59)</option>
            <option value="low">Low (0–29)</option>
          </select>
          <select
            aria-label="Sort friction findings"
            className="select"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
          >
            <option value="score_desc">Sort: Risk Score (High → Low)</option>
            <option value="score_asc">Sort: Risk Score (Low → High)</option>
            <option value="cart_desc">Sort: Cart Value (High → Low)</option>
            <option value="session_asc">Sort: Session Ref (A → Z)</option>
          </select>
          <span style={{ fontSize: '0.82rem', color: '#475569' }}>
            Showing {filtered.length} of {findings.length} finding(s)
          </span>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            style={{ marginLeft: 'auto' }}
            disabled={evalLoading}
            onClick={handleLoadEval}
          >
            <FlaskConical size={13} /> {evalLoading ? 'Evaluating...' : 'NLP Fixture Eval (EN + TE)'}
          </button>
          <input
            ref={histCsvRef}
            type="file"
            accept=".csv"
            style={{ display: 'none' }}
            onChange={handleHistoricalPaymentEval}
          />
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={paymentEvalBusy}
            onClick={() => histCsvRef.current?.click()}
          >
            <Upload size={13} /> {paymentEvalBusy ? 'Evaluating...' : 'Eval Payment ML (Historical CSV)'}
          </button>
        </div>

        {paymentEvalError && (
          <div className="banner banner-error" style={{ marginTop: 10, marginBottom: 0 }}>
            <span><strong>Payment ML Eval Error:</strong> {paymentEvalError}</span>
          </div>
        )}

        {paymentEval && (
          <div style={{ marginTop: 12, padding: 12, background: '#f0f9ff', border: '1px solid #bae6fd', borderRadius: 8 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 6 }}>
              <strong style={{ fontSize: '0.84rem' }}>
                Historical Payment-Failure Logistic Regression Holdout Evaluation
              </strong>
              <span className="badge badge-info">Non-Synthetic Holdout</span>
            </div>
            <div style={{ fontSize: '0.78rem', color: '#334155', marginBottom: 8 }}>
              {paymentEval.disclosure}
            </div>
            <div className="info-grid">
              <div className="info-tile">
                <div className="info-tile-label">Sessions (Train / Holdout)</div>
                <div className="info-tile-value">{paymentEval.train_sessions} / {paymentEval.holdout_sessions}</div>
              </div>
              <div className="info-tile">
                <div className="info-tile-label">Holdout Accuracy / F1</div>
                <div className="info-tile-value">
                  {formatRatioAsPercent(paymentEval.holdout_accuracy, 1)} / {formatRatioAsPercent(paymentEval.holdout_f1, 1)}
                </div>
              </div>
              <div className="info-tile">
                <div className="info-tile-label">Precision / Recall</div>
                <div className="info-tile-value">
                  {formatRatioAsPercent(paymentEval.holdout_precision, 1)} / {formatRatioAsPercent(paymentEval.holdout_recall, 1)}
                </div>
              </div>
            </div>
          </div>
        )}

        {evalError && (
          <div className="banner banner-error" style={{ marginTop: 10, marginBottom: 0 }}>
            <span><strong>NLP Eval Error:</strong> {evalError}</span>
          </div>
        )}

        {nlpEval && (
          <div style={{ marginTop: 12, padding: 12, background: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: 8 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
              <strong style={{ fontSize: '0.84rem' }}>
                Held-Out Demonstration Fixture Evaluation ({nlpEval.runtime_mode})
              </strong>
              <span className="badge badge-synthetic">Demo Fixture Only — Not Production Accuracy</span>
            </div>
            <div style={{ fontSize: '0.79rem', color: '#475569', marginBottom: 8 }}>
              {nlpEval.disclosure}
            </div>
            <div className="info-grid">
              <div className="info-tile">
                <div className="info-tile-label">English Fixture ({nlpEval.english_eval.sample_count} samples)</div>
                <div className="info-tile-value">
                  {nlpEval.english_eval.correct_count}/{nlpEval.english_eval.sample_count} (
                  {formatRatioAsPercent(nlpEval.english_eval.fixture_accuracy, 0)})
                </div>
              </div>
              <div className="info-tile">
                <div className="info-tile-label">Telugu &amp; Tenglish Fixture ({nlpEval.telugu_eval.sample_count} samples)</div>
                <div className="info-tile-value">
                  {nlpEval.telugu_eval.correct_count}/{nlpEval.telugu_eval.sample_count} (
                  {formatRatioAsPercent(nlpEval.telugu_eval.fixture_accuracy, 0)})
                </div>
              </div>
              <div className="info-tile">
                <div className="info-tile-label">Training Corpus Size</div>
                <div className="info-tile-value">{nlpEval.training_sample_count} curated examples</div>
              </div>
            </div>
          </div>
        )}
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
                  marginBottom: 14,
                }}
              >
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    <strong style={{ fontSize: '1rem' }}>{item.session_key}</strong>
                    <span className={`badge badge-${item.risk_level}`}>
                      Friction Risk Indicator (heuristic): {item.risk_score}/100 ({item.risk_level})
                    </span>
                    <span className="badge badge-info">{formatCategory(item.primary_category)}</span>
                    {item.is_synthetic && <span className="badge badge-synthetic">Synthetic Demo</span>}
                  </div>
                  <div style={{ fontSize: '0.82rem', color: '#475569', marginTop: 4 }}>
                    Customer Ref: <code>{item.customer_id}</code> · Peak Cart (Est.):{' '}
                    {formatCurrency(item.cart_value)} · Status: {item.purchase_status}
                  </div>
                </div>

                <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                  <button
                    className="btn btn-outline btn-sm"
                    onClick={() => onInspectSession(item.session_id)}
                  >
                    Timeline &amp; Prefix Playback
                  </button>
                  <button
                    className="btn btn-primary btn-sm"
                    onClick={() => onJumpToRecovery(item.session_id)}
                  >
                    Recovery Action <ArrowRight size={13} />
                  </button>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: 18 }}>
                <div>
                  <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: 6 }}>
                    Likely Root Cause <span className="badge badge-hypothesis">Hypothesis</span>
                  </div>
                  <p style={{ margin: '5px 0 12px', fontWeight: 600, color: '#0f172a', fontSize: '0.9rem' }}>
                    {item.likely_root_cause}
                  </p>

                  <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: 5, marginBottom: 6 }}>
                    <Layers size={13} /> 4-Dimension Score Breakdown (Total: {item.risk_score}/100)
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 12 }}>
                    {item.score_breakdown.map((sb, i) => {
                      const cap = DIMENSION_CAPS[sb.factor] || 35;
                      const pct = Math.min(100, Math.round((sb.points / cap) * 100));
                      return (
                        <div
                          key={`${sb.factor}-${i}`}
                          style={{ padding: '8px 10px', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 8 }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.81rem' }}>
                            <strong>{sb.factor}</strong>
                            <span><strong>+{sb.points}</strong> / {cap} pts</span>
                          </div>
                          <div className="score-bar-track">
                            <div
                              className="score-bar-fill"
                              style={{ width: `${pct}%`, background: barColor(item.risk_level) }}
                            />
                          </div>
                          <div style={{ fontSize: '0.77rem', color: '#475569', marginTop: 4 }}>
                            {sb.detail}
                            {sb.evidence_uids && sb.evidence_uids.length > 0 && (
                              <span style={{ display: 'block', marginTop: 2 }}>
                                Evidence: {sb.evidence_uids.map((uid) => (
                                  <code key={uid} style={{ marginRight: 4 }}>{uid}</code>
                                ))}
                              </span>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {item.causal_hypotheses && item.causal_hypotheses.length > 0 && (
                    <div>
                      <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: 5 }}>
                        <GitBranch size={13} /> Ranked Signal Hypotheses (Not Causal Proof)
                      </div>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 6 }}>
                        {item.causal_hypotheses.map((hyp) => (
                          <div
                            key={hyp.rank}
                            style={{ padding: '7px 10px', background: '#f0f9ff', border: '1px solid #bae6fd', borderRadius: 8, fontSize: '0.8rem' }}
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
                </div>

                <div>
                  {earliestTrigger && (
                    <div
                      style={{
                        padding: '9px 11px',
                        background: '#ecfdf5',
                        border: '1px solid #a7f3d0',
                        borderRadius: 8,
                        fontSize: '0.8rem',
                        marginBottom: 12,
                        color: '#065f46',
                      }}
                    >
                      <Zap size={13} style={{ verticalAlign: 'middle' }} />{' '}
                      <strong>Pre-Exit Prefix Trigger (Step {earliestTrigger.step_index}):</strong>{' '}
                      Indicator reached <strong>{earliestTrigger.risk_score}/100</strong> before exit →{' '}
                      {earliestTrigger.in_session_trigger}
                    </div>
                  )}

                  <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>
                    Observed Event Evidence ({item.evidence.length})
                  </div>
                  {item.evidence.length === 0 ? (
                    <p style={{ fontSize: '0.83rem', color: '#64748b' }}>No specific failure events logged.</p>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 6 }}>
                      {item.evidence.map((ev, i) => (
                        <div
                          key={`${ev.event_uid}-${i}`}
                          style={{ padding: '8px 10px', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 8, fontSize: '0.8rem' }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 4 }}>
                            <span>
                              <code>{ev.event_uid}</code> · <strong>{ev.event_type}</strong>{' '}
                              <span style={{ color: '#64748b' }}>({ev.page})</span>
                            </span>
                            <span style={{ fontSize: '0.74rem', color: '#64748b' }}>
                              {formatDateTime(ev.timestamp)}
                            </span>
                          </div>
                          <div style={{ color: '#334155', marginTop: 2 }}>{ev.detail}</div>
                        </div>
                      ))}
                    </div>
                  )}

                  {item.feedback_items && item.feedback_items.length > 0 && (
                    <div style={{ marginTop: 12 }}>
                      <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: 5 }}>
                        <MessageSquareText size={13} /> Demo NLP Feedback Theme
                      </div>
                      {item.feedback_items.map((fb) => (
                        <div
                          key={fb.id}
                          style={{ marginTop: 6, padding: 10, background: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: 8, fontSize: '0.8rem' }}
                        >
                          <div style={{ fontStyle: 'italic' }}>"{fb.feedback_text}"</div>
                          <div style={{ marginTop: 5, display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
                            <span className={`badge ${fb.is_ambiguous ? 'badge-medium' : 'badge-info'}`}>
                              {fb.predicted_theme} ({Math.round((fb.confidence || 0) * 100)}% model score)
                            </span>
                            {fb.language && (
                              <span className="badge badge-neutral">lang: {fb.language}</span>
                            )}
                            {fb.is_ambiguous && (
                              <span className="badge badge-neutral">Ambiguous / Unknown Fallback</span>
                            )}
                            <span style={{ fontSize: '0.72rem', color: '#64748b' }}>{fb.model_disclosure}</span>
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
