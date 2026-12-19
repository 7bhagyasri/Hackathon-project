import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  GitBranch,
  MessageSquareText,
  PlayCircle,
  RotateCcw,
  Search,
  ShoppingBag,
  Zap,
} from 'lucide-react';
import { fetchSessionDetail, runAnalysis, uploadCsvFile } from '../api';
import {
  MOBILE_SIMULATION_STEPS,
  formatCategory,
  statusBadgeClass,
} from '../constants';
import { formatCurrency, formatDateTime } from '../utils/formatters';

export default function JourneyExplorer({
  sessions,
  selectedSessionId,
  onSelectSession,
  filters,
  onFilterChange,
  onDataChanged,
}) {
  const [detail, setDetail] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState('');
  const [prefixStep, setPrefixStep] = useState(1);

  const [simStepCount, setSimStepCount] = useState(1);
  const [simOpen, setSimOpen] = useState(false);
  const [simBusy, setSimBusy] = useState(false);
  const [simMsg, setSimMsg] = useState('');
  const [simError, setSimError] = useState('');

  useEffect(() => {
    if (!selectedSessionId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setLoadingDetail(true);
    setError('');
    fetchSessionDetail(selectedSessionId)
      .then((data) => {
        if (!cancelled) {
          setDetail(data);
          const trajLen = data?.friction?.prefix_trajectory?.length || 1;
          setPrefixStep(trajLen);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setDetail(null);
          setError(err.message || 'Unable to load session details.');
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingDetail(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedSessionId]);

  const handleIngestSimulation = async () => {
    setSimBusy(true);
    setSimMsg('');
    setSimError('');
    try {
      const baseMs = Date.now();
      let offsetSec = 0;
      const lines = [
        'session_id,customer_id,customer_name,customer_email,channel,device,timestamp,event_type,page,product_name,cart_value,error_code,feedback_text,is_synthetic,metadata',
      ];
      const stepsToExport = MOBILE_SIMULATION_STEPS.slice(0, simStepCount);
      for (const s of stepsToExport) {
        if (s.step === 2) {
          for (let c = 0; c < 2; c += 1) {
            offsetSec += 25;
            const ts = new Date(baseMs + offsetSec * 1000).toISOString();
            lines.push(
              `SIM-MOBILE-001,SIM-CUST-1,Synthetic Shopper,demo@example-synthetic.test,mobile_web,mobile,${ts},product_compare,/compare,NovaPhone 5G Pro,0,,,true,"{""compared"":2}"`
            );
          }
          continue;
        }
        offsetSec += s.csv_row.delta_sec;
        const ts = new Date(baseMs + offsetSec * 1000).toISOString();
        const metaEscaped = s.csv_row.metadata.replace(/"/g, '""');
        lines.push(
          `SIM-MOBILE-001,SIM-CUST-1,Synthetic Shopper,demo@example-synthetic.test,mobile_web,mobile,${ts},${s.csv_row.event_type},${s.csv_row.page},${s.csv_row.product_name},${s.csv_row.cart_value},,,true,"${metaEscaped}"`
        );
      }
      const blob = new Blob([lines.join('\n')], { type: 'text/csv' });
      const file = new File([blob], 'simulated_mobile_journey.csv', { type: 'text/csv' });
      await uploadCsvFile(file, false);
      await runAnalysis(true);
      setSimMsg('Ingested synthetic session SIM-MOBILE-001 into SQLite and analyzed via backend.');
      if (onDataChanged) await onDataChanged();
      onSelectSession('SIM-MOBILE-001');
    } catch (err) {
      setSimError(`Simulation upload error: ${err.message}`);
    } finally {
      setSimBusy(false);
    }
  };

  const trajectory = detail?.friction?.prefix_trajectory || [];
  const activePrefix = trajectory[Math.min(prefixStep - 1, Math.max(0, trajectory.length - 1))];
  const simCurrent = MOBILE_SIMULATION_STEPS[simStepCount - 1];

  return (
    <div>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="filters-row">
          <div style={{ position: 'relative', flex: '1 1 220px' }}>
            <Search
              size={15}
              aria-hidden="true"
              style={{ position: 'absolute', left: 10, top: 11, color: '#64748b' }}
            />
            <input
              aria-label="Search sessions"
              className="input"
              style={{ width: '100%', paddingLeft: 32 }}
              placeholder="Search session ID, customer ref, or channel..."
              value={filters.search}
              onChange={(e) => onFilterChange({ ...filters, search: e.target.value })}
            />
          </div>
          <select
            aria-label="Filter by purchase status"
            className="select"
            value={filters.status}
            onChange={(e) => onFilterChange({ ...filters, status: e.target.value })}
          >
            <option value="">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="abandoned">Abandoned</option>
            <option value="browsing_only">Browsing Only</option>
          </select>
          <select
            aria-label="Filter by friction category"
            className="select"
            value={filters.friction_category}
            onChange={(e) => onFilterChange({ ...filters, friction_category: e.target.value })}
          >
            <option value="">All Friction Categories</option>
            <option value="payment_friction">Payment Friction</option>
            <option value="delivery_uncertainty">Delivery Uncertainty</option>
            <option value="poor_recommendation">Poor Recommendations</option>
            <option value="product_uncertainty">Product Uncertainty</option>
            <option value="checkout_abandonment">Checkout Abandonment</option>
            <option value="none">No Blocking Friction</option>
          </select>
          <select
            aria-label="Filter by risk level"
            className="select"
            value={filters.risk_level || ''}
            onChange={(e) => onFilterChange({ ...filters, risk_level: e.target.value })}
          >
            <option value="">All Risk Levels</option>
            <option value="critical">Critical (80–100)</option>
            <option value="high">High (60–79)</option>
            <option value="medium">Medium (30–59)</option>
            <option value="low">Low (0–29)</option>
          </select>
          <button
            className="btn btn-outline"
            onClick={() => setSimOpen((v) => !v)}
            aria-expanded={simOpen}
          >
            <PlayCircle size={15} /> {simOpen ? 'Hide Step Demo' : 'Step-Through Demo'}
          </button>
        </div>

        {simOpen && (
          <div
            style={{
              marginTop: 14,
              padding: 14,
              background: '#f8fafc',
              border: '1px solid #cbd5e1',
              borderRadius: 10,
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, marginBottom: 10 }}>
              <div>
                <strong>Interactive Mid-Session Walkthrough (Synthetic 5G Phone Example)</strong>
                <div style={{ fontSize: '0.79rem', color: '#475569' }}>
                  Illustrative synthetic steps demonstrating how heuristic risk evolves prior to exit
                </div>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button className="btn btn-outline btn-sm" onClick={() => setSimStepCount(1)}>
                  <RotateCcw size={13} /> Reset
                </button>
                <button
                  className="btn btn-primary btn-sm"
                  disabled={simStepCount >= MOBILE_SIMULATION_STEPS.length}
                  onClick={() => setSimStepCount((c) => Math.min(MOBILE_SIMULATION_STEPS.length, c + 1))}
                >
                  Next Step ({simStepCount}/{MOBILE_SIMULATION_STEPS.length})
                </button>
                <button
                  className="btn btn-navy btn-sm"
                  disabled={simBusy}
                  onClick={handleIngestSimulation}
                >
                  {simBusy ? 'Saving...' : 'Persist to SQLite'}
                </button>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 10 }}>
              {MOBILE_SIMULATION_STEPS.slice(0, simStepCount).map((s) => (
                <div
                  key={s.step}
                  style={{
                    padding: 10,
                    background: '#fff',
                    border: s.step === simStepCount ? '2px solid #0284c7' : '1px solid #e2e8f0',
                    borderRadius: 8,
                    fontSize: '0.8rem',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6 }}>
                    <strong>Step {s.step}: {s.event_type}</strong>
                    <span className={`badge badge-${s.risk_level}`}>{s.risk_score}/100</span>
                  </div>
                  <div style={{ color: '#475569', marginTop: 4 }}>{s.detail}</div>
                </div>
              ))}
            </div>

            <div className="banner banner-info" style={{ marginTop: 10, marginBottom: 0 }}>
              <div>
                <strong>Prefix Heuristic Indicator (Step {simCurrent.step}):</strong>{' '}
                {simCurrent.risk_score}/100 (heuristic, not probability) · Hypothesis:{' '}
                <strong>{simCurrent.predicted_cause}</strong>
                {simCurrent.in_session_trigger && (
                  <div style={{ marginTop: 3 }}>
                    <Zap size={13} style={{ verticalAlign: 'middle' }} />{' '}
                    <strong>Suggested In-Session Assist:</strong> {simCurrent.in_session_trigger}
                  </div>
                )}
                {simMsg && <div style={{ marginTop: 4, color: '#065f46', fontWeight: 600 }}>{simMsg}</div>}
                {simError && <div style={{ marginTop: 4, color: '#991b1b', fontWeight: 600 }}>{simError}</div>}
              </div>
            </div>
          </div>
        )}
      </div>

      {sessions.length === 0 ? (
        <div className="empty-state">
          <ShoppingBag size={36} color="#64748b" />
          <h3>No Matching Sessions</h3>
          <p>Adjust or clear your filters, upload a CSV, or load the synthetic demo dataset.</p>
        </div>
      ) : (
        <div className="split-grid">
          <div className="card" style={{ padding: 0 }}>
            <div style={{ padding: '13px 16px', borderBottom: '1px solid #e2e8f0', fontWeight: 700, fontSize: '0.9rem' }}>
              Sessions ({sessions.length})
            </div>
            <div className="table-wrap" style={{ maxHeight: 620, overflowY: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Session</th>
                    <th>Customer Ref</th>
                    <th>Status</th>
                    <th>Cart</th>
                    <th>Risk</th>
                  </tr>
                </thead>
                <tbody>
                  {sessions.map((s) => (
                    <tr
                      key={s.id}
                      className={`clickable ${
                        selectedSessionId === s.id || selectedSessionId === s.session_key
                          ? 'selected-row'
                          : ''
                      }`}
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
                          {s.channel} · {s.event_count} events
                        </div>
                      </td>
                      <td>
                        <div><code>{s.customer_id}</code></div>
                        {s.is_synthetic && <span className="badge badge-synthetic">Synthetic</span>}
                      </td>
                      <td>
                        <span className={`badge ${statusBadgeClass(s.purchase_status)}`}>
                          {s.purchase_status.replace('_', ' ')}
                        </span>
                      </td>
                      <td>{formatCurrency(s.cart_value)}</td>
                      <td>
                        {s.risk_score !== null && s.risk_score !== undefined ? (
                          <span className={`badge badge-${s.risk_level || 'neutral'}`}>
                            {s.risk_score}
                          </span>
                        ) : (
                          <span className="badge badge-neutral">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            {!selectedSessionId && (
              <div style={{ color: '#64748b', padding: 28, textAlign: 'center' }}>
                Select a session on the left to inspect observed events and inferred friction hypotheses.
              </div>
            )}
            {loadingDetail && (
              <div style={{ padding: 12 }}>
                <div className="skeleton" style={{ height: 22, width: '40%', marginBottom: 12 }} />
                <div className="skeleton" style={{ height: 64, marginBottom: 12 }} />
                <div className="skeleton" style={{ height: 140 }} />
              </div>
            )}
            {error && (
              <div className="banner banner-error" role="alert">
                <span><strong>Error loading session:</strong> {error}</span>
                <button className="btn btn-outline btn-sm" onClick={() => onSelectSession(selectedSessionId)}>
                  Retry
                </button>
              </div>
            )}
            {detail && !loadingDetail && (
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                  <div>
                    <h3 style={{ margin: 0 }}>{detail.session_key}</h3>
                    <div style={{ fontSize: '0.82rem', color: '#475569' }}>
                      Ref: <code>{detail.customer_id}</code> · {detail.device} / {detail.channel} · Source: <code>{detail.source_batch}</code>
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
                    {detail.is_synthetic && <span className="badge badge-synthetic">Synthetic Demo</span>}
                    <span className={`badge ${statusBadgeClass(detail.purchase_status)}`}>
                      {detail.purchase_status.replace('_', ' ')}
                    </span>
                  </div>
                </div>

                <div className="info-grid" style={{ margin: '14px 0' }}>
                  <div className="info-tile">
                    <div className="info-tile-label">Peak Cart Value (Est.)</div>
                    <div className="info-tile-value">{formatCurrency(detail.cart_value)}</div>
                  </div>
                  <div className="info-tile">
                    <div className="info-tile-label">Checkout Attempts</div>
                    <div className="info-tile-value">{detail.checkout_attempts}</div>
                  </div>
                  <div className="info-tile">
                    <div className="info-tile-label">Payment Failures</div>
                    <div className="info-tile-value" style={{ color: detail.payment_failures > 0 ? '#dc2626' : 'inherit' }}>
                      {detail.payment_failures}
                    </div>
                  </div>
                  <div className="info-tile">
                    <div className="info-tile-label">Max Gap / Duration</div>
                    <div className="info-tile-value">
                      {detail.max_time_gap_seconds}s / {detail.duration_seconds}s
                    </div>
                  </div>
                </div>

                {/* Clear separation: Inferred Hypotheses vs Observed Facts */}
                {detail.friction && (
                  <div
                    style={{
                      padding: 12,
                      background: '#f0f9ff',
                      border: '1px solid #bae6fd',
                      borderRadius: 10,
                      marginBottom: 14,
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 6 }}>
                      <strong style={{ fontSize: '0.84rem', display: 'flex', alignItems: 'center', gap: 6 }}>
                        <GitBranch size={14} color="#0284c7" /> Inferred Root-Cause Hypothesis
                      </strong>
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        <span className="badge badge-hypothesis">Inferred (Not Proven Fact)</span>
                        <span className={`badge badge-${detail.friction.risk_level}`}>
                          Risk Indicator: {detail.friction.risk_score}/100
                        </span>
                      </div>
                    </div>
                    <div style={{ fontSize: '0.84rem', color: '#0f172a', fontWeight: 500 }}>
                      {detail.friction.likely_root_cause}
                    </div>
                    <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: 3 }}>
                      Primary Category: <strong>{formatCategory(detail.friction.primary_category)}</strong> ·{' '}
                      Heuristic 0–100 indicator, not an abandonment probability.
                    </div>
                  </div>
                )}

                {detail.feedback_items && detail.feedback_items.length > 0 && (
                  <div style={{ marginBottom: 14 }}>
                    <h4 style={{ margin: '8px 0 6px', fontSize: '0.86rem', display: 'flex', alignItems: 'center', gap: 6 }}>
                      <MessageSquareText size={15} color="#0284c7" /> Customer Feedback &amp; Demo NLP Classification
                    </h4>
                    {detail.feedback_items.map((fb) => (
                      <div
                        key={fb.id}
                        style={{
                          padding: 10,
                          background: '#f8fafc',
                          border: '1px solid #e2e8f0',
                          borderRadius: 8,
                          fontSize: '0.82rem',
                          marginBottom: 8,
                        }}
                      >
                        <div style={{ fontStyle: 'italic', color: '#0f172a' }}>"{fb.feedback_text}"</div>
                        <div style={{ marginTop: 6, display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                          <span className={`badge ${fb.is_ambiguous ? 'badge-medium' : 'badge-info'}`}>
                            {fb.predicted_theme} ({Math.round((fb.confidence || 0) * 100)}% model score)
                          </span>
                          {fb.is_ambiguous && (
                            <span className="badge badge-neutral">Ambiguous / Fallback</span>
                          )}
                          <span style={{ fontSize: '0.73rem', color: '#64748b' }}>{fb.model_disclosure}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {trajectory.length > 0 && activePrefix && (
                  <div
                    style={{
                      padding: 12,
                      background: '#f8fafc',
                      border: '1px solid #cbd5e1',
                      borderRadius: 8,
                      marginBottom: 14,
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
                      <strong style={{ fontSize: '0.83rem' }}>
                        Prefix Playback (Step {activePrefix.step_index} of {trajectory.length})
                      </strong>
                      <span className={`badge badge-${activePrefix.risk_level}`}>
                        Indicator at Step {activePrefix.step_index}: {activePrefix.risk_score}/100
                      </span>
                    </div>
                    <input
                      aria-label="Mid-session prefix step slider"
                      type="range"
                      min={1}
                      max={trajectory.length}
                      value={prefixStep}
                      onChange={(e) => setPrefixStep(Number(e.target.value))}
                      style={{ width: '100%' }}
                    />
                    <div style={{ fontSize: '0.8rem', color: '#334155', marginTop: 4 }}>
                      Step event: <strong>{activePrefix.event_type}</strong> on <code>{activePrefix.page}</code> ·{' '}
                      Inferred cause: <strong>{formatCategory(activePrefix.predicted_primary_cause)}</strong>
                      {activePrefix.in_session_trigger && (
                        <div style={{ marginTop: 3, color: '#0369a1', fontWeight: 600 }}>
                          Suggested in-session assist: {activePrefix.in_session_trigger}
                        </div>
                      )}
                    </div>
                  </div>
                )}

                <h4 style={{ margin: '10px 0 4px', fontSize: '0.88rem', display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Clock size={15} /> Observed Event Timeline ({detail.events.length} events)
                  <span className="badge badge-low" style={{ marginLeft: 4 }}>Observed Facts</span>
                </h4>
                <div className="timeline">
                  {detail.events.map((ev, idx) => {
                    const isErr = ev.event_type === 'payment_failed' || Boolean(ev.error_code);
                    const isOk = ev.event_type === 'purchase_complete';
                    const highlighted = idx < prefixStep;
                    return (
                      <div
                        key={ev.id}
                        className={`timeline-item ${isErr ? 'error' : isOk ? 'success' : ''}`}
                        style={{ opacity: highlighted || trajectory.length === 0 ? 1 : 0.45 }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 6, fontSize: '0.82rem' }}>
                          <strong style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                            {isErr && <AlertCircle size={14} color="#dc2626" />}
                            {isOk && <CheckCircle2 size={14} color="#059669" />}
                            {ev.event_type}
                            <code style={{ fontWeight: 400 }}>{ev.event_uid}</code>
                          </strong>
                          <span style={{ color: '#64748b', fontSize: '0.77rem' }}>
                            {formatDateTime(ev.timestamp)}
                          </span>
                        </div>
                        <div style={{ fontSize: '0.79rem', color: '#475569', marginTop: 3 }}>
                          Page: <code>{ev.page}</code>
                          {ev.product_name ? ` · Product: ${ev.product_name}` : ''}
                          {ev.cart_value > 0 ? ` · Cart: ${formatCurrency(ev.cart_value)}` : ''}
                          {ev.metadata?.shipping_fee ? ` · Shipping Fee: ${formatCurrency(ev.metadata.shipping_fee)}` : ''}
                          {ev.metadata?.query ? ` · Query: "${ev.metadata.query}"` : ''}
                          {ev.error_code ? (
                            <span style={{ color: '#b91c1c', fontWeight: 600 }}>
                              {' '}· Error: {ev.error_code}
                            </span>
                          ) : null}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
