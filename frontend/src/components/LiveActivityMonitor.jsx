import React, { useState } from 'react';
import {
  Activity,
  AlertCircle,
  Pause,
  Play,
  RefreshCw,
  Send,
} from 'lucide-react';
import { ingestEvents } from '../api';
import { useLiveEvents } from '../hooks/useLiveEvents';
import { formatCurrency, formatDateTime, formatTimeAgo } from '../utils/formatters';

const POLL_OPTIONS = [
  { label: '3s', value: 3000 },
  { label: '5s', value: 5000 },
  { label: '10s', value: 10000 },
  { label: '30s', value: 30000 },
];

export default function LiveActivityMonitor({ onInspectSession, onEventIngested }) {
  const [eventTypeFilter, setEventTypeFilter] = useState('');
  const [limit, setLimit] = useState(50);
  const [testBusy, setTestBusy] = useState(false);
  const [testMsg, setTestMsg] = useState('');
  const [testError, setTestError] = useState('');

  const {
    events,
    loading,
    error,
    paused,
    intervalMs,
    lastRefreshed,
    pollingNote,
    connectionState,
    setIntervalMs,
    togglePause,
    refresh,
  } = useLiveEvents({
    initialIntervalMs: 5000,
    limit,
    eventType: eventTypeFilter,
  });

  const handleSendSampleEvent = async () => {
    setTestBusy(true);
    setTestMsg('');
    setTestError('');
    try {
      const uid = `DEMO-API-${Date.now()}`;
      const res = await ingestEvents({
        event_uid: uid,
        session_key: 'API-TEST-SESSION-001',
        customer_id: 'SYN-API-USER-01',
        timestamp: new Date().toISOString(),
        event_type: 'payment_failed',
        page: '/checkout/payment',
        product_name: 'NovaPhone 5G Pro',
        cart_value: 499.0,
        error_code: 'CARD_DECLINED_3DS',
        channel: 'web',
        device: 'desktop',
        is_synthetic: true,
        metadata: { source: 'live_activity_manual_test' },
      });
      setTestMsg(`${res.message} (marked synthetic)`);
      await refresh();
      if (onEventIngested) onEventIngested();
    } catch (err) {
      setTestError(err.message || 'Failed to send test event.');
    } finally {
      setTestBusy(false);
    }
  };

  const stateBadge =
    connectionState === 'connected'
      ? { cls: 'badge-low', label: 'Polling Active' }
      : connectionState === 'paused'
      ? { cls: 'badge-medium', label: 'Polling Paused' }
      : connectionState === 'error'
      ? { cls: 'badge-critical', label: 'Polling Error' }
      : { cls: 'badge-info', label: 'Connecting...' };

  return (
    <div>
      <div className="banner banner-info">
        <div>
          <strong>Polling Transparency Notice:</strong> {pollingNote} Events shown here are strictly
          persisted SQLite records returned by <code>GET /api/events/recent</code>. No fabricated
          stream events are generated when idle.
        </div>
        <span className={`badge ${stateBadge.cls}`}>{stateBadge.label}</span>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="filters-row" style={{ justifyContent: 'space-between' }}>
          <div className="filters-row">
            <button
              className="btn btn-outline btn-sm"
              onClick={togglePause}
            >
              {paused ? <Play size={14} /> : <Pause size={14} />}
              {paused ? 'Resume Polling' : 'Pause Polling'}
            </button>
            <button
              className="btn btn-outline btn-sm"
              onClick={refresh}
              disabled={loading}
            >
              <RefreshCw size={14} /> Refresh Now
            </button>
            <select
              aria-label="Polling interval"
              className="select"
              value={intervalMs}
              onChange={(e) => setIntervalMs(Number(e.target.value))}
            >
              {POLL_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  Poll every {opt.label}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by event type"
              className="select"
              value={eventTypeFilter}
              onChange={(e) => setEventTypeFilter(e.target.value)}
            >
              <option value="">All Event Types</option>
              <option value="page_view">page_view</option>
              <option value="search">search</option>
              <option value="add_to_cart">add_to_cart</option>
              <option value="checkout_start">checkout_start</option>
              <option value="shipping_info">shipping_info</option>
              <option value="payment_attempt">payment_attempt</option>
              <option value="payment_failed">payment_failed</option>
              <option value="purchase_complete">purchase_complete</option>
              <option value="exit_intent">exit_intent</option>
            </select>
            <select
              aria-label="Max events to load"
              className="select"
              value={limit}
              onChange={(e) => setLimit(Number(e.target.value))}
            >
              <option value={25}>Latest 25</option>
              <option value={50}>Latest 50</option>
              <option value={100}>Latest 100</option>
            </select>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <span style={{ fontSize: '0.78rem', color: '#64748b' }}>
              Last refreshed: <strong>{formatTimeAgo(lastRefreshed)}</strong>
            </span>
            <button
              className="btn btn-primary btn-sm"
              disabled={testBusy}
              onClick={handleSendSampleEvent}
            >
              <Send size={13} /> {testBusy ? 'Sending...' : 'Send Synthetic Test Event'}
            </button>
          </div>
        </div>

        {testMsg && (
          <div className="banner banner-success" style={{ marginTop: 12, marginBottom: 0 }}>
            <span>{testMsg}</span>
          </div>
        )}
        {testError && (
          <div className="banner banner-error" style={{ marginTop: 12, marginBottom: 0 }}>
            <span><strong>Error:</strong> {testError}</span>
          </div>
        )}
      </div>

      {error && (
        <div className="banner banner-error" role="alert">
          <span><strong>Activity feed error:</strong> {error}</span>
          <button className="btn btn-outline btn-sm" onClick={refresh}>Retry</button>
        </div>
      )}

      {loading && events.length === 0 ? (
        <div className="card">
          <div className="skeleton" style={{ height: 22, width: '35%', marginBottom: 14 }} />
          <div className="skeleton" style={{ height: 180 }} />
        </div>
      ) : events.length === 0 ? (
        <div className="empty-state">
          <Activity size={36} color="#64748b" />
          <h3>No Persisted Events Found</h3>
          <p>
            No events are currently stored in SQLite matching your filter. Load the synthetic demo,
            upload a CSV, or click <strong>Send Synthetic Test Event</strong> to test{' '}
            <code>POST /api/events</code>.
          </p>
        </div>
      ) : (
        <div className="card" style={{ padding: 0 }}>
          <div style={{ padding: '13px 16px', borderBottom: '1px solid #e2e8f0', fontWeight: 700, fontSize: '0.9rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span>Recent Ingested Events ({events.length})</span>
            <span style={{ fontSize: '0.76rem', color: '#64748b', fontWeight: 500 }}>
              Sorted by timestamp DESC, id DESC
            </span>
          </div>
          <div className="table-wrap" style={{ maxHeight: 580, overflowY: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Event UID</th>
                  <th>Event Type</th>
                  <th>Session Ref</th>
                  <th>Timestamp (Local)</th>
                  <th>Page</th>
                  <th>Cart / Error</th>
                  <th>Source</th>
                </tr>
              </thead>
              <tbody>
                {events.map((ev) => {
                  const isErr = ev.event_type === 'payment_failed' || Boolean(ev.error_code);
                  return (
                    <tr key={ev.id}>
                      <td><code>{ev.event_uid}</code></td>
                      <td>
                        <span className={`badge ${isErr ? 'badge-critical' : ev.event_type === 'purchase_complete' ? 'badge-low' : 'badge-neutral'}`}>
                          {isErr && <AlertCircle size={11} />}
                          {ev.event_type}
                        </span>
                      </td>
                      <td>
                        <button
                          className="btn btn-outline btn-sm"
                          onClick={() => onInspectSession && onInspectSession(ev.session_id)}
                        >
                          {ev.session_key}
                        </button>
                      </td>
                      <td style={{ fontSize: '0.79rem', whiteSpace: 'nowrap' }}>
                        {formatDateTime(ev.timestamp)}
                      </td>
                      <td><code>{ev.page}</code></td>
                      <td>
                        {ev.cart_value > 0 && (
                          <span style={{ marginRight: 8 }}>{formatCurrency(ev.cart_value)}</span>
                        )}
                        {ev.error_code && (
                          <span style={{ color: '#b91c1c', fontWeight: 600, fontSize: '0.78rem' }}>
                            {ev.error_code}
                          </span>
                        )}
                        {ev.cart_value <= 0 && !ev.error_code && '—'}
                      </td>
                      <td>
                        {ev.is_synthetic ? (
                          <span className="badge badge-synthetic">Synthetic</span>
                        ) : (
                          <span className="badge badge-info">Uploaded / API</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
