import React, { useEffect, useState } from 'react';
import {
  Search,
  Clock,
  ShoppingBag,
  AlertCircle,
  CheckCircle2,
  PlayCircle,
  RotateCcw,
  Zap,
} from 'lucide-react';
import { fetchSessionDetail, runAnalysis, uploadCsvFile } from '../api';
import {
  MOBILE_SIMULATION_STEPS,
  formatCategory,
  statusBadgeClass,
} from '../constants';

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

  // Interactive Step-by-Step Mobile Phone Scenario Simulator state
  const [simStepCount, setSimStepCount] = useState(1);
  const [simOpen, setSimOpen] = useState(false);
  const [simBusy, setSimBusy] = useState(false);
  const [simMsg, setSimMsg] = useState('');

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
        if (!cancelled) setError(err.message);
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
    try {
      const baseMs = Date.now();
      let offsetSec = 0;
      const lines = [
        'session_id,customer_id,customer_name,customer_email,channel,device,timestamp,event_type,page,product_name,cart_value,error_code,feedback_text,is_synthetic,metadata',
      ];
      const stepsToExport = MOBILE_SIMULATION_STEPS.slice(0, simStepCount);
      for (const s of stepsToExport) {
        if (s.step === 2) {
          // Emit two product_compare rows to match real detector signal
          for (let c = 0; c < 2; c += 1) {
            offsetSec += 25;
            const ts = new Date(baseMs + offsetSec * 1000).toISOString();
            lines.push(
              `SIM-MOBILE-001,SIM-CUST-1,Demo Shopper,shopper@example-synthetic.test,mobile_web,mobile,${ts},product_compare,/compare,NovaPhone 5G Pro,0,,,true,"{""compared"":2}"`
            );
          }
          continue;
        }
        offsetSec += s.csv_row.delta_sec;
        const ts = new Date(baseMs + offsetSec * 1000).toISOString();
        const metaEscaped = s.csv_row.metadata.replace(/"/g, '""');
        lines.push(
          `SIM-MOBILE-001,SIM-CUST-1,Demo Shopper,shopper@example-synthetic.test,mobile_web,mobile,${ts},${s.csv_row.event_type},${s.csv_row.page},${s.csv_row.product_name},${s.csv_row.cart_value},,,true,"${metaEscaped}"`
        );
      }
      const blob = new Blob([lines.join('\n')], { type: 'text/csv' });
      const file = new File([blob], 'simulated_mobile_journey.csv', { type: 'text/csv' });
      await uploadCsvFile(file, false);
      await runAnalysis(true);
      setSimMsg('Ingested SIM-MOBILE-001 into SQLite and analyzed via backend!');
      if (onDataChanged) await onDataChanged();
      onSelectSession('SIM-MOBILE-001');
    } catch (err) {
      setSimMsg(`Simulation upload error: ${err.message}`);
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
        <div className="filters-row" style={{ marginBottom: 0 }}>
          <div style={{ position: 'relative', flex: '1 1 240px' }}>
            <Search
              size={15}
              style={{ position: 'absolute', left: 10, top: 11, color: '#64748b' }}
            />
            <input
              className="input"
              style={{ width: '100%', paddingLeft: 32 }}
              placeholder="Search session ID, customer ID, or name..."
              value={filters.search}
              onChange={(e) => onFilterChange({ ...filters, search: e.target.value })}
            />
          </div>
          <select
            className="select"
            value={filters.status}
            onChange={(e) => onFilterChange({ ...filters, status: e.target.value })}
          >
            <option value="">All Purchase Statuses</option>
            <option value="completed">Completed</option>
            <option value="abandoned">Abandoned</option>
            <option value="browsing_only">Browsing Only</option>
          </select>
          <select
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
          <button
            className="btn btn-outline"
            onClick={() => setSimOpen((v) => !v)}
          >
            <PlayCircle size={15} /> {simOpen ? 'Hide Journey Simulator' : 'Simulate Live Customer Step'}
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
                <strong>Interactive Live Journey Simulator (5G Mobile Phone Scenario)</strong>
                <div style={{ fontSize: '0.8rem', color: '#475569' }}>
                  Step through a customer session before exit to observe mid-session risk prediction &amp; real-time triggers
                </div>
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  className="btn btn-outline"
                  onClick={() => setSimStepCount(1)}
                >
                  <RotateCcw size={14} /> Reset
                </button>
                <button
                  className="btn btn-primary"
                  disabled={simStepCount >= MOBILE_SIMULATION_STEPS.length}
                  onClick={() => setSimStepCount((c) => Math.min(MOBILE_SIMULATION_STEPS.length, c + 1))}
                >
                  Next Customer Step ({simStepCount}/{MOBILE_SIMULATION_STEPS.length})
                </button>
                <button
                  className="btn btn-secondary"
                  disabled={simBusy}
                  onClick={handleIngestSimulation}
                >
                  {simBusy ? 'Saving...' : 'Run in Backend DB'}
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
                    border: s.step === simStepCount ? '2px solid #4f46e5' : '1px solid #e2e8f0',
                    borderRadius: 8,
                    fontSize: '0.8rem',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <strong>Step {s.step}: {s.event_type}</strong>
                    <span className={`badge badge-${s.risk_level}`}>{s.risk_score}/100</span>
                  </div>
                  <div style={{ color: '#475569', marginTop: 4 }}>{s.detail}</div>
                </div>
              ))}
            </div>

            <div className="banner banner-info" style={{ marginTop: 10, marginBottom: 0 }}>
              <div>
                <strong>Mid-Session Prediction (Step {simCurrent.step}):</strong>{' '}
                Risk Indicator <strong>{simCurrent.risk_score}/100</strong> · Predicted Cause:{' '}
                <strong>{simCurrent.predicted_cause}</strong>
                {simCurrent.in_session_trigger && (
                  <div style={{ marginTop: 3 }}>
                    <Zap size={13} style={{ verticalAlign: 'middle' }} /> <strong>In-Session Trigger:</strong>{' '}
                    {simCurrent.in_session_trigger}
                  </div>
                )}
                {simMsg && <div style={{ marginTop: 4, color: '#065f46', fontWeight: 600 }}>{simMsg}</div>}
              </div>
            </div>
          </div>
        )}
      </div>

      {sessions.length === 0 ? (
        <div className="empty-state">
          <ShoppingBag size={36} color="#64748b" />
          <h3>No Matching Sessions</h3>
          <p>Try clearing filters, uploading a CSV, or loading the synthetic demo dataset.</p>
        </div>
      ) : (
        <div className="split-grid">
          <div className="card" style={{ padding: 0 }}>
            <div style={{ padding: '14px 16px', borderBottom: '1px solid #e2e8f0', fontWeight: 700 }}>
              Sessions ({sessions.length})
            </div>
            <div className="table-wrap" style={{ maxHeight: 600, overflowY: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Session</th>
                    <th>Customer</th>
                    <th>Status</th>
                    <th>Cart</th>
                    <th>Risk</th>
                  </tr>
                </thead>
                <tbody>
                  {sessions.map((s) => (
                    <tr
                      key={s.id}
                      className={`clickable ${selectedSessionId === s.id || selectedSessionId === s.session_key ? 'selected-row' : ''}`}
                      onClick={() => onSelectSession(s.id)}
                    >
                      <td>
                        <div style={{ fontWeight: 600 }}>{s.session_key}</div>
                        <div style={{ fontSize: '0.75rem', color: '#64748b' }}>
                          {s.channel} · {s.event_count} events
                        </div>
                      </td>
                      <td>
                        <div>{s.customer_name || s.customer_id}</div>
                        {s.is_synthetic && <span className="badge badge-synthetic">Synthetic</span>}
                      </td>
                      <td>
                        <span className={`badge ${statusBadgeClass(s.purchase_status)}`}>
                          {s.purchase_status.replace('_', ' ')}
                        </span>
                      </td>
                      <td>${s.cart_value.toFixed(2)}</td>
                      <td>
                        {s.risk_score !== null && s.risk_score !== undefined ? (
                          <span className={`badge badge-${s.risk_level || 'neutral'}`}>
                            {s.risk_score}
                          </span>
                        ) : (
                          <span className="badge badge-neutral">Unanalyzed</span>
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
              <div style={{ color: '#64748b', padding: 24, textAlign: 'center' }}>
                Select a session on the left to inspect its chronological event timeline.
              </div>
            )}
            {loadingDetail && <div style={{ padding: 24 }}>Loading session timeline...</div>}
            {error && <div className="banner banner-error">{error}</div>}
            {detail && !loadingDetail && (
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                  <div>
                    <h3 style={{ margin: 0 }}>{detail.session_key}</h3>
                    <div style={{ fontSize: '0.84rem', color: '#475569' }}>
                      {detail.customer_name || detail.customer_id} ({detail.customer_id}) ·{' '}
                      {detail.device} / {detail.channel}
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                    {detail.is_synthetic && <span className="badge badge-synthetic">Synthetic</span>}
                    <span className={`badge ${statusBadgeClass(detail.purchase_status)}`}>
                      {detail.purchase_status.replace('_', ' ')}
                    </span>
                  </div>
                </div>

                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))',
                    gap: 10,
                    margin: '14px 0',
                    padding: 12,
                    background: '#f8fafc',
                    borderRadius: 8,
                    fontSize: '0.82rem',
                  }}
                >
                  <div>
                    <div style={{ color: '#64748b' }}>Peak Cart Value</div>
                    <strong>${detail.cart_value.toFixed(2)}</strong>
                  </div>
                  <div>
                    <div style={{ color: '#64748b' }}>Checkout Attempts</div>
                    <strong>{detail.checkout_attempts}</strong>
                  </div>
                  <div>
                    <div style={{ color: '#64748b' }}>Payment Failures</div>
                    <strong style={{ color: detail.payment_failures > 0 ? '#dc2626' : 'inherit' }}>
                      {detail.payment_failures}
                    </strong>
                  </div>
                  <div>
                    <div style={{ color: '#64748b' }}>Max Gap / Duration</div>
                    <strong>
                      {detail.max_time_gap_seconds}s / {detail.duration_seconds}s
                    </strong>
                  </div>
                </div>

                {trajectory.length > 0 && activePrefix && (
                  <div
                    style={{
                      padding: 12,
                      background: '#eef2ff',
                      border: '1px solid #c7d2fe',
                      borderRadius: 8,
                      marginBottom: 14,
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                      <strong style={{ fontSize: '0.84rem' }}>
                        Mid-Session Prefix Prediction (Step {activePrefix.step_index} of {trajectory.length})
                      </strong>
                      <span className={`badge badge-${activePrefix.risk_level}`}>
                        Risk at Step {activePrefix.step_index}: {activePrefix.risk_score}/100
                      </span>
                    </div>
                    <input
                      type="range"
                      min={1}
                      max={trajectory.length}
                      value={prefixStep}
                      onChange={(e) => setPrefixStep(Number(e.target.value))}
                      style={{ width: '100%' }}
                    />
                    <div style={{ fontSize: '0.81rem', color: '#1e1b4b', marginTop: 4 }}>
                      Event: <strong>{activePrefix.event_type}</strong> on <code>{activePrefix.page}</code> · Predicted Cause:{' '}
                      <strong>{formatCategory(activePrefix.predicted_primary_cause)}</strong>
                      {activePrefix.in_session_trigger && (
                        <div style={{ marginTop: 3, color: '#4338ca', fontWeight: 600 }}>
                          In-Session Trigger: {activePrefix.in_session_trigger}
                        </div>
                      )}
                    </div>
                  </div>
                )}

                <h4 style={{ margin: '12px 0 6px', display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Clock size={15} /> Chronological Event Timeline ({detail.events.length} events)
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
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem' }}>
                          <strong style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                            {isErr && <AlertCircle size={14} color="#dc2626" />}
                            {isOk && <CheckCircle2 size={14} color="#059669" />}
                            {ev.event_type}
                          </strong>
                          <span style={{ color: '#64748b' }}>
                            {new Date(ev.timestamp).toLocaleString()}
                          </span>
                        </div>
                        <div style={{ fontSize: '0.8rem', color: '#475569', marginTop: 3 }}>
                          Page: <code>{ev.page}</code>
                          {ev.product_name ? ` · Product: ${ev.product_name}` : ''}
                          {ev.cart_value > 0 ? ` · Cart: $${ev.cart_value.toFixed(2)}` : ''}
                          {ev.metadata?.shipping_fee ? ` · Shipping Fee: $${Number(ev.metadata.shipping_fee).toFixed(2)}` : ''}
                          {ev.metadata?.query ? ` · Query: "${ev.metadata.query}"` : ''}
                          {ev.error_code ? (
                            <span style={{ color: '#b91c1c', fontWeight: 600 }}>
                              {' '}
                              · Error: {ev.error_code}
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
