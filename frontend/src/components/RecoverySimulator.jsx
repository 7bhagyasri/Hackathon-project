import React, { useState } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import { Calculator, FlaskConical, Play } from 'lucide-react';
import { compareRecoveryScenarios } from '../api';
import { formatCurrency, formatRatioAsPercent } from '../utils/formatters';

const DEFAULT_INTERVENTION_SPECS = [
  {
    key: 'payment_retry_assist',
    label: 'Payment Retry / Alternate Payment',
    cost_per_session: 0.25,
    discount_rate: 0.0,
    response_low: 0.08,
    response_mid: 0.16,
    response_high: 0.26,
  },
  {
    key: 'delivery_clarification',
    label: 'Delivery Info Clarification',
    cost_per_session: 0.1,
    discount_rate: 0.0,
    response_low: 0.04,
    response_mid: 0.09,
    response_high: 0.15,
  },
  {
    key: 'product_faq_assist',
    label: 'Product Specs / FAQ Assist',
    cost_per_session: 0.15,
    discount_rate: 0.0,
    response_low: 0.03,
    response_mid: 0.08,
    response_high: 0.14,
  },
  {
    key: 'human_support_callback',
    label: 'Human Support Callback',
    cost_per_session: 6.5,
    discount_rate: 0.0,
    response_low: 0.07,
    response_mid: 0.15,
    response_high: 0.25,
  },
  {
    key: 'free_shipping_incentive',
    label: 'Free-Shipping Waiver',
    cost_per_session: 12.0,
    discount_rate: 0.0,
    response_low: 0.06,
    response_mid: 0.13,
    response_high: 0.22,
  },
  {
    key: 'targeted_discount_10pct',
    label: 'Targeted 10% Discount',
    cost_per_session: 0.0,
    discount_rate: 0.1,
    response_low: 0.07,
    response_mid: 0.14,
    response_high: 0.24,
  },
];

export default function RecoverySimulator({ sessions = [] }) {
  const [cohortMode, setCohortMode] = useState('all_unpurchased');
  const [selectedCategory, setSelectedCategory] = useState('payment_friction');
  const [selectedSessionId, setSelectedSessionId] = useState('');
  const [customCount, setCustomCount] = useState(50);
  const [customCartTotal, setCustomCartTotal] = useState(10000);
  const [grossMarginPct, setGrossMarginPct] = useState(35);
  const [baselineConvPct, setBaselineConvPct] = useState(5);
  const [specs, setSpecs] = useState(DEFAULT_INTERVENTION_SPECS);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const updateSpec = (idx, field, value) => {
    setSpecs((prev) =>
      prev.map((item, i) => (i === idx ? { ...item, [field]: Number(value) } : item))
    );
  };

  const handleRunSimulation = async () => {
    setBusy(true);
    setError('');
    try {
      const payload = {
        gross_margin_rate: Number(grossMarginPct) / 100,
        baseline_conversion_rate: Number(baselineConvPct) / 100,
        interventions: specs,
      };
      if (cohortMode === 'custom') {
        payload.session_count = Number(customCount);
        payload.total_cart_value = Number(customCartTotal);
      } else if (cohortMode === 'category') {
        payload.friction_category = selectedCategory;
      } else if (cohortMode === 'session') {
        if (!selectedSessionId) {
          setError('Please select a target session from the dropdown before comparing scenarios.');
          setBusy(false);
          return;
        }
        payload.session_id = Number(selectedSessionId);
      }
      const data = await compareRecoveryScenarios(payload);
      setResult(data);
    } catch (err) {
      setError(err.message || 'Simulation calculation failed.');
    } finally {
      setBusy(false);
    }
  };

  const unpurchasedSessions = sessions.filter((s) => !s.purchased);

  const chartData = (result?.scenarios || []).map((sc) => ({
    name: sc.label.length > 22 ? `${sc.label.slice(0, 20)}…` : sc.label,
    'Gross Margin (Mid)': sc.mid.expected_gross_margin,
    'Cost (Mid)': sc.mid.incentive_and_ops_cost,
    'Net Value (Mid)': sc.mid.estimated_net_value,
  }));

  return (
    <div>
      <div className="banner banner-warning" role="status">
        <div>
          <strong>Scenario estimate — not measured uplift or a validated prediction.</strong>{' '}
          Outputs below are deterministic math from the editable assumptions you enter. No single
          intervention is guaranteed best without a controlled A/B experiment.
        </div>
        <span className="badge badge-synthetic">Scenario Estimate</span>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title"><Calculator size={16} color="#0284c7" /> Cohort &amp; Economic Assumptions</h3>
            <p className="card-desc">Choose a persisted cohort from SQLite or enter custom hypothetical values</p>
          </div>
          <button className="btn btn-primary" disabled={busy} onClick={handleRunSimulation}>
            <Play size={14} /> {busy ? 'Calculating...' : 'Compare Scenarios'}
          </button>
        </div>

        <div className="info-grid" style={{ marginBottom: 14 }}>
          <div>
            <label className="form-label" htmlFor="sim-cohort-mode">Cohort Source</label>
            <select
              id="sim-cohort-mode"
              className="select"
              style={{ width: '100%' }}
              value={cohortMode}
              onChange={(e) => setCohortMode(e.target.value)}
            >
              <option value="all_unpurchased">All Unpurchased Sessions (DB)</option>
              <option value="category">By Friction Category (DB)</option>
              <option value="session">Single Session (DB)</option>
              <option value="custom">Custom Manual Cohort</option>
            </select>
          </div>

          {cohortMode === 'category' && (
            <div>
              <label className="form-label" htmlFor="sim-category">Friction Category</label>
              <select
                id="sim-category"
                className="select"
                style={{ width: '100%' }}
                value={selectedCategory}
                onChange={(e) => setSelectedCategory(e.target.value)}
              >
                <option value="payment_friction">Payment Friction</option>
                <option value="delivery_uncertainty">Delivery Uncertainty</option>
                <option value="product_uncertainty">Product Uncertainty</option>
                <option value="poor_recommendation">Poor Recommendations</option>
                <option value="checkout_abandonment">Checkout Abandonment</option>
              </select>
            </div>
          )}

          {cohortMode === 'session' && (
            <div>
              <label className="form-label" htmlFor="sim-session">Target Session</label>
              <select
                id="sim-session"
                className="select"
                style={{ width: '100%' }}
                value={selectedSessionId}
                onChange={(e) => setSelectedSessionId(e.target.value)}
              >
                <option value="">Select unpurchased session...</option>
                {unpurchasedSessions.slice(0, 100).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.session_key} ({formatCurrency(s.cart_value)})
                  </option>
                ))}
              </select>
            </div>
          )}

          {cohortMode === 'custom' && (
            <>
              <div>
                <label className="form-label" htmlFor="sim-count">Session Count</label>
                <input
                  id="sim-count"
                  type="number"
                  min={0}
                  className="input"
                  style={{ width: '100%' }}
                  value={customCount}
                  onChange={(e) => setCustomCount(e.target.value)}
                />
              </div>
              <div>
                <label className="form-label" htmlFor="sim-cart">Total Cart Value ($)</label>
                <input
                  id="sim-cart"
                  type="number"
                  min={0}
                  step="10"
                  className="input"
                  style={{ width: '100%' }}
                  value={customCartTotal}
                  onChange={(e) => setCustomCartTotal(e.target.value)}
                />
              </div>
            </>
          )}

          <div>
            <label className="form-label" htmlFor="sim-margin">Estimated Gross Margin (%)</label>
            <input
              id="sim-margin"
              type="number"
              min={0}
              max={100}
              className="input"
              style={{ width: '100%' }}
              value={grossMarginPct}
              onChange={(e) => setGrossMarginPct(e.target.value)}
            />
          </div>

          <div>
            <label className="form-label" htmlFor="sim-baseline">Baseline Conversion Assumption (%)</label>
            <input
              id="sim-baseline"
              type="number"
              min={0}
              max={100}
              className="input"
              style={{ width: '100%' }}
              value={baselineConvPct}
              onChange={(e) => setBaselineConvPct(e.target.value)}
            />
          </div>
        </div>

        <details>
          <summary style={{ cursor: 'pointer', fontSize: '0.83rem', fontWeight: 600, color: '#0284c7' }}>
            Edit Per-Intervention Cost &amp; Assumed Response Ranges ({specs.length} interventions)
          </summary>
          <div className="table-wrap" style={{ marginTop: 10 }}>
            <table>
              <thead>
                <tr>
                  <th>Intervention</th>
                  <th>Ops/Waiver Cost ($/sess)</th>
                  <th>Discount Rate (0–1)</th>
                  <th>Resp Low (0–1)</th>
                  <th>Resp Mid (0–1)</th>
                  <th>Resp High (0–1)</th>
                </tr>
              </thead>
              <tbody>
                {specs.map((sp, idx) => (
                  <tr key={sp.key}>
                    <td style={{ fontWeight: 600 }}>{sp.label}</td>
                    <td>
                      <input
                        aria-label={`${sp.label} cost per session`}
                        type="number"
                        step="0.25"
                        min={0}
                        className="input"
                        style={{ width: 90 }}
                        value={sp.cost_per_session}
                        onChange={(e) => updateSpec(idx, 'cost_per_session', e.target.value)}
                      />
                    </td>
                    <td>
                      <input
                        aria-label={`${sp.label} discount rate`}
                        type="number"
                        step="0.01"
                        min={0}
                        max={1}
                        className="input"
                        style={{ width: 80 }}
                        value={sp.discount_rate}
                        onChange={(e) => updateSpec(idx, 'discount_rate', e.target.value)}
                      />
                    </td>
                    <td>
                      <input
                        aria-label={`${sp.label} low response rate`}
                        type="number"
                        step="0.01"
                        min={0}
                        max={1}
                        className="input"
                        style={{ width: 80 }}
                        value={sp.response_low}
                        onChange={(e) => updateSpec(idx, 'response_low', e.target.value)}
                      />
                    </td>
                    <td>
                      <input
                        aria-label={`${sp.label} mid response rate`}
                        type="number"
                        step="0.01"
                        min={0}
                        max={1}
                        className="input"
                        style={{ width: 80 }}
                        value={sp.response_mid}
                        onChange={(e) => updateSpec(idx, 'response_mid', e.target.value)}
                      />
                    </td>
                    <td>
                      <input
                        aria-label={`${sp.label} high response rate`}
                        type="number"
                        step="0.01"
                        min={0}
                        max={1}
                        className="input"
                        style={{ width: 80 }}
                        value={sp.response_high}
                        onChange={(e) => updateSpec(idx, 'response_high', e.target.value)}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </div>

      {error && (
        <div className="banner banner-error" role="alert">
          <span><strong>Validation / API Error:</strong> {error}</span>
        </div>
      )}

      {!result && !error && (
        <div className="empty-state">
          <FlaskConical size={36} color="#0284c7" />
          <h3>Ready to Compare Scenario Assumptions</h3>
          <p>
            Select a cohort or enter custom values above and click <strong>Compare Scenarios</strong>{' '}
            to compute transparent low / mid / high scenario ranges via{' '}
            <code>POST /api/simulator/compare</code>.
          </p>
        </div>
      )}

      {result && (
        <div>
          <div className="info-grid" style={{ marginBottom: 16 }}>
            <div className="info-tile">
              <div className="info-tile-label">Cohort Source</div>
              <div className="info-tile-value"><code>{result.cohort_source}</code></div>
            </div>
            <div className="info-tile">
              <div className="info-tile-label">Sessions</div>
              <div className="info-tile-value">{result.cohort.session_count}</div>
            </div>
            <div className="info-tile">
              <div className="info-tile-label">Total Cart Value (Cohort)</div>
              <div className="info-tile-value">{formatCurrency(result.cohort.total_cart_value)}</div>
            </div>
            <div className="info-tile">
              <div className="info-tile-label">Avg Cart / Margin / Baseline</div>
              <div className="info-tile-value">
                {formatCurrency(result.cohort.average_cart_value)} ·{' '}
                {formatRatioAsPercent(result.cohort.gross_margin_rate, 0)} ·{' '}
                {formatRatioAsPercent(result.cohort.baseline_conversion_rate, 0)}
              </div>
            </div>
          </div>

          <div className="card" style={{ marginBottom: 16 }}>
            <div className="card-header">
              <div>
                <h3 className="card-title">Scenario Comparison — Midpoint Estimates (Illustrative)</h3>
                <p className="card-desc">
                  Gross margin, incentive/ops cost, and estimated net value separated clearly
                </p>
              </div>
            </div>
            <div style={{ width: '100%', height: 300 }}>
              <ResponsiveContainer>
                <BarChart data={chartData} margin={{ top: 10, right: 16, left: 0, bottom: 26 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#334155' }} interval={0} angle={-12} textAnchor="end" height={60} />
                  <YAxis tick={{ fontSize: 11, fill: '#334155' }} />
                  <Tooltip formatter={(value) => formatCurrency(value)} />
                  <Legend />
                  <Bar dataKey="Gross Margin (Mid)" fill="#0284c7" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Cost (Mid)" fill="#d97706" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Net Value (Mid)" fill="#059669" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card" style={{ marginBottom: 16 }}>
            <div className="card-header">
              <h3 className="card-title">Detailed Low / Mid / High Scenario Table</h3>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Intervention</th>
                    <th>Assumed Resp Range</th>
                    <th>Gross Value (Mid)</th>
                    <th>Cost (Mid)</th>
                    <th>Net Value Range (Low → High)</th>
                    <th>Validation Note</th>
                  </tr>
                </thead>
                <tbody>
                  {result.scenarios.map((sc) => (
                    <tr key={sc.key}>
                      <td>
                        <strong>{sc.label}</strong>
                        <div style={{ fontSize: '0.74rem', color: '#64748b' }}>{sc.description}</div>
                      </td>
                      <td>
                        {formatRatioAsPercent(sc.assumptions.response_low, 0)}–
                        {formatRatioAsPercent(sc.assumptions.response_high, 0)}
                      </td>
                      <td>{formatCurrency(sc.mid.expected_gross_value)}</td>
                      <td>{formatCurrency(sc.mid.incentive_and_ops_cost)}</td>
                      <td>
                        <span className={`badge ${sc.mid.estimated_net_value >= 0 ? 'badge-low' : 'badge-critical'}`}>
                          Mid: {formatCurrency(sc.mid.estimated_net_value)}
                        </span>
                        <div style={{ fontSize: '0.74rem', color: '#475569', marginTop: 3 }}>
                          {formatCurrency(sc.low.estimated_net_value)} →{' '}
                          {formatCurrency(sc.high.estimated_net_value)}
                        </div>
                      </td>
                      <td style={{ fontSize: '0.78rem', color: '#475569' }}>
                        {sc.validation_recommendation}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <h3 className="card-title" style={{ marginBottom: 8 }}>Transparent Calculation Formulas</h3>
            <div className="formula-box">
              {result.formulas.map((line) => (
                <div key={line}>{line}</div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
