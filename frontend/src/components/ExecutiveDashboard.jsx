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
import {
  Activity,
  ArrowRight,
  DollarSign,
  Info,
  ShieldAlert,
  ShieldCheck,
  TrendingDown,
  Users,
  Wrench,
} from 'lucide-react';
import { CATEGORY_COLORS, formatCategory } from '../constants';
import { formatCurrency, formatPercent } from '../utils/formatters';

export default function ExecutiveDashboard({
  dashboard,
  sessions = [],
  report,
  onLoadDemo,
  onInspectSession,
  onJumpToRecovery,
  loading,
}) {
  if (loading && !dashboard) {
    return (
      <div>
        <div className="kpi-grid">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="kpi-card">
              <div className="skeleton" style={{ height: 12, width: '55%', marginBottom: 12 }} />
              <div className="skeleton" style={{ height: 30, width: '40%', marginBottom: 8 }} />
              <div className="skeleton" style={{ height: 12, width: '75%' }} />
            </div>
          ))}
        </div>
        <div className="charts-grid">
          <div className="card"><div className="skeleton" style={{ height: 260 }} /></div>
          <div className="card"><div className="skeleton" style={{ height: 260 }} /></div>
        </div>
      </div>
    );
  }

  if (!dashboard || dashboard.total_sessions === 0) {
    return (
      <div className="empty-state">
        <Activity size={40} color="#0284c7" />
        <h3>No Customer Journey Data Loaded Yet</h3>
        <p>
          Upload a customer journey CSV file using the top toolbar or load the clearly labelled
          synthetic demonstration dataset (150 sessions) to run friction detection and recovery
          decision support.
        </p>
        <button className="btn btn-primary" onClick={onLoadDemo} disabled={loading}>
          {loading ? 'Loading Demo...' : 'Load Synthetic Demo (150 Sessions)'}
        </button>
      </div>
    );
  }

  const highPrioritySessions = [...sessions]
    .filter((s) => !s.purchased && (s.risk_score || 0) >= 60)
    .sort((a, b) => (b.risk_score || 0) - (a.risk_score || 0) || (b.cart_value || 0) - (a.cart_value || 0))
    .slice(0, 8);

  const abandonRate =
    dashboard.total_sessions > 0
      ? (dashboard.abandoned_sessions / dashboard.total_sessions) * 100
      : 0;

  return (
    <div>
      {dashboard.synthetic_session_count > 0 && (
        <div className="banner banner-warning" role="status">
          <div>
            <strong>SYNTHETIC DEMO DATA ACTIVE:</strong> {dashboard.synthetic_session_count} of{' '}
            {dashboard.total_sessions} session(s) are generated demonstration records, not real
            customer data. {dashboard.nlp_model_disclosure}
          </div>
          <span className="badge badge-synthetic">Synthetic Demo Data</span>
        </div>
      )}

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label"><Users size={14} /> Total Sessions</div>
          <div className="kpi-value">{dashboard.total_sessions.toLocaleString()}</div>
          <div className="kpi-sub">
            {dashboard.completed_sessions} completed · {dashboard.browsing_only_sessions} browsing only
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label"><TrendingDown size={14} /> Abandoned Sessions</div>
          <div className="kpi-value" style={{ color: '#d97706' }}>
            {dashboard.abandoned_sessions.toLocaleString()}
          </div>
          <div className="kpi-sub">{formatPercent(abandonRate)} of total sessions</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label"><ShieldAlert size={14} /> High-Risk Sessions</div>
          <div className="kpi-value" style={{ color: '#dc2626' }}>
            {dashboard.high_risk_sessions.toLocaleString()}
          </div>
          <div className="kpi-sub">
            Risk Indicator ≥ 60 (Avg: {dashboard.average_risk_score}/100 heuristic)
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label"><DollarSign size={14} /> Est. Cart Value at Risk</div>
          <div className="kpi-value" style={{ color: '#0284c7' }}>
            {formatCurrency(dashboard.estimated_cart_value_at_risk)}
          </div>
          <div className="kpi-sub">
            <span className="badge badge-info">Heuristic Estimate</span> Not guaranteed revenue
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label"><ShieldCheck size={14} /> Est. Net Margin Protected</div>
          <div className="kpi-value" style={{ color: '#059669' }}>
            {formatCurrency(dashboard.estimated_net_margin_protected)}
          </div>
          <div className="kpi-sub">
            <span className="badge badge-low">35% Margin Heuristic</span> After incentive cost
          </div>
        </div>
      </div>

      <div className="charts-grid">
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Friction Category Distribution</h3>
              <p className="card-desc">Session counts by primary detected friction category</p>
            </div>
          </div>
          <div style={{ width: '100%', height: 290 }}>
            <ResponsiveContainer>
              <BarChart
                data={dashboard.friction_distribution}
                margin={{ top: 10, right: 16, left: 0, bottom: 26 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 11, fill: '#334155' }}
                  interval={0}
                  angle={-15}
                  textAnchor="end"
                  height={64}
                />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#334155' }} />
                <Tooltip
                  formatter={(value, name) =>
                    name === 'estimated_cart_value_at_risk'
                      ? [`${formatCurrency(value)} (est.)`, 'Est. Cart at Risk']
                      : [value, 'Sessions']
                  }
                />
                <Bar dataKey="count" name="Sessions" radius={[6, 6, 0, 0]}>
                  {dashboard.friction_distribution.map((entry) => (
                    <Cell
                      key={entry.category}
                      fill={CATEGORY_COLORS[entry.category] || '#0284c7'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Conversion Funnel</h3>
              <p className="card-desc">Observed session progression &amp; stage-to-stage conversion</p>
            </div>
          </div>
          <div style={{ width: '100%', height: 230 }}>
            <ResponsiveContainer>
              <BarChart
                data={dashboard.funnel}
                layout="vertical"
                margin={{ top: 6, right: 24, left: 26, bottom: 6 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: '#334155' }} />
                <YAxis type="category" dataKey="stage" width={132} tick={{ fontSize: 12, fill: '#0f172a' }} />
                <Tooltip
                  formatter={(value, _name, props) => [
                    `${value} sessions (${props.payload.conversion_from_previous_pct}% from prior stage)`,
                    'Volume',
                  ]}
                />
                <Bar dataKey="count" name="Sessions" fill="#0284c7" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 8 }}>
            {dashboard.funnel.map((st) => (
              <span key={st.stage} className="badge badge-neutral">
                {st.stage}: {st.count} ({st.conversion_from_previous_pct}%)
              </span>
            ))}
          </div>
        </div>
      </div>

      {highPrioritySessions.length > 0 && (
        <div className="card" style={{ marginBottom: 18 }}>
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <ShieldAlert size={16} color="#dc2626" /> High-Priority Recovery Queue (Top {highPrioritySessions.length})
              </h3>
              <p className="card-desc">
                Unpurchased sessions with Friction Risk Indicator ≥ 60, backed directly by GET /api/sessions
              </p>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Session Ref</th>
                  <th>Customer Ref</th>
                  <th>Primary Friction</th>
                  <th>Risk Indicator (Heuristic)</th>
                  <th>Peak Cart Value (Est.)</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {highPrioritySessions.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <strong>{s.session_key}</strong>
                      <div style={{ fontSize: '0.74rem', color: '#64748b' }}>
                        {s.channel} · {s.event_count} events
                      </div>
                    </td>
                    <td>
                      <code>{s.customer_id}</code>{' '}
                      {s.is_synthetic && <span className="badge badge-synthetic">Synthetic</span>}
                    </td>
                    <td>{formatCategory(s.primary_friction)}</td>
                    <td>
                      <span className={`badge badge-${s.risk_level || 'high'}`}>
                        {s.risk_score}/100 ({s.risk_level})
                      </span>
                    </td>
                    <td>{formatCurrency(s.cart_value)}</td>
                    <td>
                      <div style={{ display: 'flex', gap: 6 }}>
                        {onInspectSession && (
                          <button
                            className="btn btn-outline btn-sm"
                            onClick={() => onInspectSession(s.id)}
                          >
                            Inspect
                          </button>
                        )}
                        {onJumpToRecovery && (
                          <button
                            className="btn btn-primary btn-sm"
                            onClick={() => onJumpToRecovery(s.id)}
                          >
                            Recover <ArrowRight size={12} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {dashboard.systemic_fixes && dashboard.systemic_fixes.length > 0 && (
        <div className="card" style={{ marginBottom: 18 }}>
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <Wrench size={16} color="#0284c7" /> Top Systemic UX &amp; Business Fixes
              </h3>
              <p className="card-desc">
                Aggregated root-cause patterns across funnel pages, catalog SKUs, and payment errors
              </p>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Dimension</th>
                  <th>Target</th>
                  <th>Affected</th>
                  <th>Est. Cart at Risk</th>
                  <th>Observed Issue</th>
                  <th>Suggested Fix</th>
                </tr>
              </thead>
              <tbody>
                {dashboard.systemic_fixes.map((fix, idx) => (
                  <tr key={`${fix.dimension}-${fix.target}-${idx}`}>
                    <td><span className="badge badge-info">{fix.dimension}</span></td>
                    <td><code>{fix.target}</code></td>
                    <td><strong>{fix.affected_sessions}</strong></td>
                    <td>{formatCurrency(fix.estimated_cart_value_at_risk)}</td>
                    <td>{fix.primary_issue}</td>
                    <td>{fix.recommended_fix}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-header" style={{ marginBottom: 8 }}>
          <h3 className="card-title">
            <Info size={16} color="#0284c7" /> Methodology &amp; Honest Disclosures
          </h3>
        </div>
        <ul style={{ margin: 0, paddingLeft: 20, fontSize: '0.83rem', color: '#475569' }}>
          <li>{dashboard.risk_score_disclosure}</li>
          <li>{dashboard.cart_value_at_risk_label}</li>
          <li>
            Net Margin Protected is a heuristic estimate assuming 35% gross margin minus targeted
            recovery incentive cost — not realized profit.
          </li>
          <li>{dashboard.nlp_model_disclosure}</li>
        </ul>
        {report && (
          <details style={{ marginTop: 12 }}>
            <summary style={{ cursor: 'pointer', fontSize: '0.84rem', fontWeight: 600, color: '#0284c7' }}>
              View Generated Executive Summary Report (GET /api/reports)
            </summary>
            <pre
              style={{
                marginTop: 10,
                padding: 12,
                background: '#f8fafc',
                border: '1px solid #e2e8f0',
                borderRadius: 8,
                fontSize: '0.79rem',
                whiteSpace: 'pre-wrap',
                overflowX: 'auto',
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
