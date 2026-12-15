import React from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import { DollarSign, Activity, Info, Wrench, ShieldCheck } from 'lucide-react';
import { CATEGORY_COLORS } from '../constants';

export default function ExecutiveDashboard({
  dashboard,
  report,
  onLoadDemo,
  loading,
}) {
  if (!dashboard || dashboard.total_sessions === 0) {
    return (
      <div className="empty-state">
        <Activity size={40} color="#4f46e5" />
        <h3>No Customer Journey Data Loaded Yet</h3>
        <p>
          Upload a customer journey CSV file above or load the clearly labelled synthetic
          demonstration dataset (~150 realistic sessions) to run friction detection and recovery
          analysis.
        </p>
        <button className="btn btn-primary" onClick={onLoadDemo} disabled={loading}>
          {loading ? 'Loading Demo...' : 'Load Synthetic Demo (150 Sessions)'}
        </button>
      </div>
    );
  }

  return (
    <div>
      {dashboard.synthetic_session_count > 0 && (
        <div className="banner banner-warning">
          <div>
            <strong>Dataset Provenance Notice:</strong> {dashboard.synthetic_session_count} of{' '}
            {dashboard.total_sessions} session(s) are <strong>synthetic demonstration data</strong>{' '}
            (not real customer records). {dashboard.nlp_model_disclosure}
          </div>
          <span className="badge badge-synthetic">Synthetic Demo Included</span>
        </div>
      )}

      <div className="kpi-grid">
        <div className="card">
          <div className="kpi-label">Total Sessions</div>
          <div className="kpi-value">{dashboard.total_sessions}</div>
          <div className="kpi-sub">
            {dashboard.completed_sessions} completed · {dashboard.browsing_only_sessions} browsing only
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">Abandoned Sessions</div>
          <div className="kpi-value" style={{ color: '#d97706' }}>
            {dashboard.abandoned_sessions}
          </div>
          <div className="kpi-sub">
            {dashboard.total_sessions > 0
              ? `${((dashboard.abandoned_sessions / dashboard.total_sessions) * 100).toFixed(1)}% of total sessions`
              : '0%'}
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">High-Risk Sessions</div>
          <div className="kpi-value" style={{ color: '#dc2626' }}>
            {dashboard.high_risk_sessions}
          </div>
          <div className="kpi-sub">
            Friction Risk Indicator ≥ 60 (Avg: {dashboard.average_risk_score}/100)
          </div>
        </div>

        <div className="card">
          <div className="kpi-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <DollarSign size={14} /> Est. Cart Value at Risk
          </div>
          <div className="kpi-value" style={{ color: '#4f46e5' }}>
            ${dashboard.estimated_cart_value_at_risk.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
          </div>
          <div className="kpi-sub">
            <span className="badge badge-info">Heuristic Estimate</span> Unpurchased carts
          </div>
        </div>

        <div className="card">
          <div className="kpi-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <ShieldCheck size={14} /> Est. Net Margin Protected
          </div>
          <div className="kpi-value" style={{ color: '#059669' }}>
            ${(dashboard.estimated_net_margin_protected || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
          </div>
          <div className="kpi-sub">
            <span className="badge badge-low">Margin-Aware</span> After targeted incentive cost
          </div>
        </div>
      </div>

      <div className="charts-grid">
        <div className="card">
          <h3 style={{ marginTop: 0, marginBottom: 4 }}>Friction Category Distribution</h3>
          <p style={{ marginTop: 0, fontSize: '0.82rem', color: '#475569' }}>
            Session counts by primary detected friction pattern
          </p>
          <div style={{ width: '100%', height: 290 }}>
            <ResponsiveContainer>
              <BarChart data={dashboard.friction_distribution} margin={{ top: 10, right: 16, left: 0, bottom: 24 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} interval={0} angle={-14} textAnchor="end" height={60} />
                <YAxis allowDecimals={false} />
                <Tooltip
                  formatter={(value, name) =>
                    name === 'estimated_cart_value_at_risk'
                      ? [`$${Number(value).toFixed(2)} (est.)`, 'Est. Cart at Risk']
                      : [value, 'Sessions']
                  }
                />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {dashboard.friction_distribution.map((entry) => (
                    <Cell
                      key={entry.category}
                      fill={CATEGORY_COLORS[entry.category] || '#4f46e5'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0, marginBottom: 4 }}>Journey Funnel Analytics</h3>
          <p style={{ marginTop: 0, fontSize: '0.82rem', color: '#475569' }}>
            Progression across observed event stages
          </p>
          <div style={{ width: '100%', height: 290 }}>
            <ResponsiveContainer>
              <BarChart
                data={dashboard.funnel}
                layout="vertical"
                margin={{ top: 10, right: 24, left: 30, bottom: 10 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" allowDecimals={false} />
                <YAxis type="category" dataKey="stage" width={130} tick={{ fontSize: 12 }} />
                <Tooltip
                  formatter={(value, _name, props) => [
                    `${value} sessions (${props.payload.conversion_from_previous_pct}% from prior stage)`,
                    'Volume',
                  ]}
                />
                <Bar dataKey="count" fill="#4f46e5" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {dashboard.systemic_fixes && dashboard.systemic_fixes.length > 0 && (
        <div className="card" style={{ marginBottom: 20 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
            <Wrench size={16} color="#4f46e5" />
            <h3 style={{ margin: 0 }}>Top Systemic Business &amp; UX Fixes</h3>
          </div>
          <p style={{ marginTop: 0, fontSize: '0.82rem', color: '#475569' }}>
            Aggregated site-wide root causes across funnel pages, catalog SKUs, and payment errors
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Dimension</th>
                  <th>Target</th>
                  <th>Affected</th>
                  <th>Est. Cart at Risk</th>
                  <th>Observed Issue</th>
                  <th>Recommended Systemic Fix</th>
                </tr>
              </thead>
              <tbody>
                {dashboard.systemic_fixes.map((fix, idx) => (
                  <tr key={idx}>
                    <td><span className="badge badge-info">{fix.dimension}</span></td>
                    <td><code>{fix.target}</code></td>
                    <td><strong>{fix.affected_sessions}</strong></td>
                    <td>${fix.estimated_cart_value_at_risk.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
                    <td>{fix.primary_issue}</td>
                    <td style={{ fontWeight: 500 }}>{fix.recommended_fix}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card">
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
          <Info size={16} color="#4f46e5" />
          <strong>Methodology &amp; Transparency Disclosures</strong>
        </div>
        <ul style={{ margin: 0, paddingLeft: 20, fontSize: '0.84rem', color: '#475569' }}>
          <li>{dashboard.risk_score_disclosure}</li>
          <li>{dashboard.cart_value_at_risk_label}</li>
          <li>Net Margin Protected is a heuristic estimate assuming 35% gross margin minus targeted recovery incentive cost.</li>
          <li>{dashboard.nlp_model_disclosure}</li>
        </ul>
        {report && (
          <details style={{ marginTop: 12 }}>
            <summary style={{ cursor: 'pointer', fontSize: '0.85rem', fontWeight: 600, color: '#4f46e5' }}>
              View Live Generated Executive Report (from GET /api/reports)
            </summary>
            <pre
              style={{
                marginTop: 10,
                padding: 12,
                background: '#f8fafc',
                border: '1px solid #e2e8f0',
                borderRadius: 8,
                fontSize: '0.8rem',
                whiteSpace: 'pre-wrap',
              }}
            >
              {report.markdown_report}
            </pre>
          </details>
        )}
      </div>
    </div>
  );
}
